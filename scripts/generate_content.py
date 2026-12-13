#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
口语训练台 · 自动内容生成脚本

工作方式：
  1. 读取 content.json（当前内容包）
  2. 调用 OpenAI 兼容的大模型接口，按本周焦点主题生成新语块 / 对话 / 话题
  3. 校验 + 去重 + 合并进原内容包，version +1，更新 updatedAt / note
  4. 写回 content.json

设计原则：
  - 零第三方依赖（仅标准库 urllib），GitHub Actions 里可直接跑。
  - 任何一步失败都不写文件（原子写），避免把坏内容提交上去。
  - chunks / dialogues / topics 三个数组任一为空则判定失败，不会覆盖源文件。
  - 合并/校验逻辑是纯函数，可用本地假数据测试（见 selftest）。

环境变量：
  LLM_API_KEY   必填。大模型 API Key。
  LLM_BASE_URL  选填。兼容 OpenAI 的接口根地址，默认 https://api.deepseek.com/v1
  LLM_MODEL     选填。模型名，默认 deepseek-chat
  CONTENT_FILE  选填。content.json 路径，默认取仓库根目录下的 content.json
  NEW_CHUNKS    选填。每次新生成语块数，默认 8
  NEW_TOPICS    选填。每次新生成话题数，默认 3
  TIMEOUT       选填。请求超时秒数，默认 120
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib import request, error

# ---------------------------------------------------------------- 配置

DEFAULT_BASE_URL = "https://api.deepseek.com/v1"
DEFAULT_MODEL = "deepseek-chat"
DEFAULT_TIMEOUT = 120

# 每期轮换的焦点主题，让每次生成的内容有侧重、不重复
FOCUS_THEMES = [
    "旅行与问路", "职场沟通", "日常闲聊", "餐厅点餐", "看医生与健康",
    "租房与居住", "求职面试", "表达观点与同意反对", "道歉感谢与回应",
    "电话与留言", "购物与砍价", "描述人与事", "节假日与庆祝",
    "兴趣爱好", "学习与自我提升", "运动与健康生活", "科技与数码",
    "交通与出行", "情绪表达", "社交邀约与婉拒",
]

CHUNK_CATS = [
    "争取时间 · 别让嘴停下来",
    "澄清与救场 · 说岔了也能拉回来",
    "表达观点 · 有立场不生硬",
    "衔接与推进 · 让对话往下走",
    "回应与共情 · 接住对方的话",
    "日常高频 · 张口就来的短句",
]

# ---------------------------------------------------------------- 工具


def beijing_today() -> str:
    tz = timezone(timedelta(hours=8))
    return datetime.now(tz).strftime("%Y-%m-%d")


def extract_json(text: str) -> dict:
    """从模型输出里稳健地解析出 JSON 对象（兼容 ```json 代码块）。"""
    text = (text or "").strip()
    if not text:
        raise ValueError("模型返回为空")
    # 去掉 markdown 代码块围栏
    if text.startswith("```"):
        lines = text.splitlines()
        if lines and lines[0].strip().startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip().startswith("```"):
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    # 直接解析
    try:
        obj = json.loads(text)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    # 退而求其次：截取第一个 { 到最后一个 }
    start, end = text.find("{"), text.rfind("}")
    if start >= 0 and end > start:
        obj = json.loads(text[start:end + 1])
        if isinstance(obj, dict):
            return obj
    raise ValueError("模型输出中找不到合法的 JSON 对象")


def _s(value: Any) -> str:
    """把任意值规范成非空字符串，空则返回 ''。"""
    if value is None:
        return ""
    return str(value).strip()


def _norm(text: str) -> str:
    """去重用的归一化：小写、去空白与常见标点。"""
    import re
    return re.sub(r"[\s，。,.!！?？'\"…—-]", "", _s(text).lower())


# ---------------------------------------------------------------- 校验 / 合并（纯函数）


def normalize_generated(raw: dict) -> dict:
    """把模型生成的原始对象规范化成 App 需要的结构，丢弃非法条目。"""
    chunks: list[dict] = []
    for item in (raw.get("chunks") or []):
        if not isinstance(item, dict):
            continue
        cat, en, zh, ex = (_s(item.get(k)) for k in ("cat", "en", "zh", "ex"))
        if en and zh:  # en / zh 必填，cat / ex 可缺失时给默认值
            chunks.append({
                "cat": cat or "日常高频 · 张口就来的短句",
                "en": en,
                "zh": zh,
                "ex": ex or en,
            })

    topics: list[dict] = []
    for item in (raw.get("topics") or []):
        if not isinstance(item, dict):
            continue
        q, h = _s(item.get("q")), _s(item.get("h"))
        try:
            lv = int(item.get("lv", 1))
        except (TypeError, ValueError):
            lv = 1
        lv = min(3, max(1, lv))
        if q:
            topics.append({"lv": lv, "q": q, "h": h or "用 today 的语块，先说三句。"})

    dialogues: list[dict] = []
    for item in (raw.get("dialogues") or [raw.get("dialogue")]):
        if not isinstance(item, dict):
            continue
        title, scene = _s(item.get("title")), _s(item.get("scene"))
        lines: list[dict] = []
        for ln in (item.get("lines") or []):
            if not isinstance(ln, dict):
                continue
            sp, en, zh = _s(ln.get("sp")), _s(ln.get("en")), _s(ln.get("zh"))
            if en:
                lines.append({"sp": sp or "A", "en": en, "zh": zh or en})
        if title and lines:
            dialogues.append({"title": title, "scene": scene or title, "lines": lines})

    return {"chunks": chunks, "topics": topics, "dialogues": dialogues}


def merge_pack(pack: dict, gen: dict, note_prefix: str = "auto") -> dict:
    """把规范化后的新内容合并进内容包，返回新的 dict（不改入参）。"""
    out = json.loads(json.dumps(pack))  # 深拷贝
    out["chunks"] = list(pack.get("chunks") or [])
    out["dialogues"] = list(pack.get("dialogues") or [])
    out["topics"] = list(pack.get("topics") or [])

    # 已有内容归一化集合，用于去重
    seen_chunks = {_norm(c.get("en", "")) for c in out["chunks"] if isinstance(c, dict)}
    seen_topics = {_norm(t.get("q", "")) for t in out["topics"] if isinstance(t, dict)}
    seen_dialogs = {_norm(d.get("title", "")) for d in out["dialogues"] if isinstance(d, dict)}

    added_chunks, added_topics, added_dialogs = 0, 0, 0

    fresh_chunks = []
    for c in gen["chunks"]:
        key = _norm(c["en"])
        if key and key not in seen_chunks:
            seen_chunks.add(key)
            fresh_chunks.append(c)
            added_chunks += 1
    # 新语块插到最前面，方便在 App 里立刻看到
    out["chunks"] = fresh_chunks + out["chunks"]

    for t in gen["topics"]:
        key = _norm(t["q"])
        if key and key not in seen_topics:
            seen_topics.add(key)
            out["topics"].append(t)
            added_topics += 1

    for d in gen["dialogues"]:
        key = _norm(d["title"])
        if key and key not in seen_dialogs:
            seen_dialogs.add(key)
            out["dialogues"].append(d)
            added_dialogs += 1

    # 合法性护栏：三个数组必须都非空
    if not out["chunks"] or not out["dialogues"] or not out["topics"]:
        raise ValueError("合并后 chunks/dialogues/topics 存在空数组，拒绝写入")

    # 版本递增
    try:
        old_ver = int(pack.get("version", 0))
    except (TypeError, ValueError):
        old_ver = 0
    out["version"] = old_ver + 1
    out["updatedAt"] = beijing_today()
    out["note"] = (
        f"{note_prefix} · 新增语块{added_chunks} / 话题{added_topics} / 对话{added_dialogs}"
    )

    if added_chunks + added_topics + added_dialogs == 0:
        raise ValueError("本次生成内容与已有内容完全重复，未产生更新")

    return out


# ---------------------------------------------------------------- 调用大模型


def build_prompt(pack: dict, theme: str, n_chunks: int, n_topics: int) -> str:
    # 给模型看几条例句，保持风格一致
    samples = [c.get("en", "") for c in (pack.get("chunks") or [])[:6] if isinstance(c, dict)]
    sample_text = "\n".join(f"- {s}" for s in samples if s)
    return f"""你是一位专业的英语口语教材编写者。请为「口语训练台」生成一批新的学习材料。

本周焦点主题：{theme}

要求：
1. chunks：生成 {n_chunks} 条地道英语口语语块，每条是一个完整英文句子。字段：
   - cat：分类，从这些里选一个（中文）：{ " / ".join(CHUNK_CATS) }
   - en：英文句子（地道、口语化、可直接使用）
   - zh：中文释义 + 一句使用场景提示（中文）
   - ex：一个使用该语块的小例句（英文）
   不要生成与下列已有句子重复或高度相似的内容：
{sample_text}

2. topics：生成 {n_topics} 个英语陪练话题，字段：
   - lv：难度，只能是 1（简单）/2（中等）/3（较难）
   - q：话题问题（英文）
   - h：中文提示，告诉学习者怎么开口

3. dialogues：生成 1 段场景跟读对话，字段：
   - title：对话标题（中文）
   - scene：场景说明（中文）
   - lines：6-10 轮对话，每项 {{"sp":"A"或"B","en":英文,"zh":中文}}

严格只输出一个 JSON 对象，不要任何解释文字、不要 markdown 代码块。格式：
{{"chunks":[{{"cat":"","en":"","zh":"","ex":""}}],
 "topics":[{{"lv":1,"q":"","h":""}}],
 "dialogues":[{{"title":"","scene":"","lines":[{{"sp":"A","en":"","zh":""}}]}}]}}"""


def call_llm(prompt: dict, api_key: str, base_url: str, model: str, timeout: int) -> dict:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "你是严谨的内容生成器，只输出合法 JSON，不输出多余文字。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.8,
        "response_format": {"type": "json_object"},
    }
    data = json.dumps(payload).encode("utf-8")
    req = request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    with request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8")
    obj = json.loads(body)
    msg = obj["choices"][0]["message"]["content"]
    return extract_json(msg)


def atomic_write(path: Path, pack: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(pack, f, ensure_ascii=False, indent=2)
        f.write("\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


# ---------------------------------------------------------------- 主流程


def main() -> int:
    api_key = os.environ.get("LLM_API_KEY", "").strip()
    if not api_key:
        print("ERROR: 缺少环境变量 LLM_API_KEY", file=sys.stderr)
        return 2
    base_url = os.environ.get("LLM_BASE_URL", DEFAULT_BASE_URL).strip() or DEFAULT_BASE_URL
    model = os.environ.get("LLM_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL
    try:
        timeout = int(os.environ.get("TIMEOUT", DEFAULT_TIMEOUT))
    except ValueError:
        timeout = DEFAULT_TIMEOUT
    try:
        n_chunks = max(1, int(os.environ.get("NEW_CHUNKS", "8")))
    except ValueError:
        n_chunks = 8
    try:
        n_topics = max(1, int(os.environ.get("NEW_TOPICS", "3")))
    except ValueError:
        n_topics = 3

    repo_root = Path(os.environ.get("GITHUB_WORKSPACE", Path.cwd()))
    content_path = Path(os.environ.get("CONTENT_FILE", ""))
    if not content_path.is_absolute():
        content_path = repo_root / (str(content_path) if str(content_path) else "content.json")

    if not content_path.exists():
        print(f"ERROR: 找不到内容文件 {content_path}", file=sys.stderr)
        return 2

    with content_path.open("r", encoding="utf-8") as f:
        pack = json.load(f)
    if not isinstance(pack, dict):
        print("ERROR: content.json 顶层不是 JSON 对象", file=sys.stderr)
        return 2

    version = pack.get("version", 1)
    try:
        version_int = int(version)
    except (TypeError, ValueError):
        version_int = 1
    theme = FOCUS_THEMES[version_int % len(FOCUS_THEMES)]
    print(f"本期主题：{theme}  |  当前版本 v{version}")

    prompt = build_prompt(pack, theme, n_chunks, n_topics)
    raw = call_llm(prompt, api_key, base_url, model, timeout)
    gen = normalize_generated(raw)
    if not gen["chunks"] and not gen["topics"] and not gen["dialogues"]:
        raise ValueError("模型未返回任何可用的 chunks/topics/dialogues")

    new_pack = merge_pack(pack, gen, note_prefix=f"本周主题「{theme}」")
    atomic_write(content_path, new_pack)
    print(
        f"OK: 已写入 {content_path}  v{version_int} -> v{new_pack['version']}  "
        f"{new_pack['note']}"
    )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001 - 顶层兜底，保证不提交坏文件
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
