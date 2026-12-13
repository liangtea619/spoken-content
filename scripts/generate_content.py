#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
口语训练台 · 自动内容生成脚本（零费用版 · 公开数据源抓取）

工作方式：
  1. 读取 content.json（当前内容包）
  2. 从内置高频词表中，按版本轮换选出本周要学的一批词
  3. 从有道词典公开接口抓取这些词的【中英对照例句】，生成语块；
     有道不可用时降级到 dictionaryapi.dev（英文释义 + 音标）。
  4. 校验 + 去重 + 合并进原内容包，version +1，更新 updatedAt / note
  5. 原子写回 content.json

特点：
  - 完全免费、无需任何 API Key、无需大模型。
  - 零第三方依赖（仅标准库 urllib），GitHub Actions 里直接跑。
  - 任何一步失败都不写文件，避免把坏内容提交上去。
  - chunks / dialogues / topics 任一为空则判定失败，不覆盖源文件。

环境变量（全部可选）：
  CONTENT_FILE   内容包路径，默认仓库根 content.json
  WORDS_PER_RUN  每次抓取的词数，默认 10
  TIMEOUT        单请求超时秒数，默认 20
"""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any
from urllib import request, parse

# ---------------------------------------------------------------- 词库
# 高频口语词，按主题分组。每周轮换一批去抓例句，几周下来覆盖全部。
WORD_BANK: list[tuple[str, str]] = [
    ("make", "日常高频 · 张口就来的短句"),
    ("take", "日常高频 · 张口就来的短句"),
    ("get", "日常高频 · 张口就来的短句"),
    ("go", "日常高频 · 张口就来的短句"),
    ("keep", "日常高频 · 张口就来的短句"),
    ("think", "表达观点 · 有立场不生硬"),
    ("know", "表达观点 · 有立场不生硬"),
    ("mean", "澄清与救场 · 说岔了也能拉回来"),
    ("say", "澄清与救场 · 说岔了也能拉回来"),
    ("tell", "澄清与救场 · 说岔了也能拉回来"),
    ("work", "职场沟通"),
    ("meeting", "职场沟通"),
    ("deadline", "职场沟通"),
    ("schedule", "职场沟通"),
    ("decision", "职场沟通"),
    ("weather", "日常高频 · 张口就来的短句"),
    ("morning", "日常高频 · 张口就来的短句"),
    ("weekend", "日常高频 · 张口就来的短句"),
    ("travel", "旅行与问路"),
    ("airport", "旅行与问路"),
    ("ticket", "旅行与问路"),
    ("hotel", "旅行与问路"),
    ("direction", "旅行与问路"),
    ("opinion", "表达观点 · 有立场不生硬"),
    ("reason", "表达观点 · 有立场不生硬"),
    ("important", "表达观点 · 有立场不生硬"),
    ("possible", "表达观点 · 有立场不生硬"),
    ("understand", "回应与共情 · 接住对方的话"),
    ("believe", "回应与共情 · 接住对方的话"),
    ("remember", "回应与共情 · 接住对方的话"),
    ("suggest", "衔接与推进 · 让对话往下走"),
    ("continue", "衔接与推进 · 让对话往下走"),
    ("start", "衔接与推进 · 让对话往下走"),
    ("finish", "衔接与推进 · 让对话往下走"),
    ("exercise", "运动与健康生活"),
    ("health", "运动与健康生活"),
    ("sleep", "运动与健康生活"),
    ("learn", "学习与自我提升"),
    ("practice", "学习与自我提升"),
    ("improve", "学习与自我提升"),
    ("question", "争取时间 · 别让嘴停下来"),
    ("answer", "争取时间 · 别让嘴停下来"),
]

YOUDAO = "https://dict.youdao.com/jsonapi?q={q}&doctype=json"
DICTAPI = "https://api.dictionaryapi.dev/api/v2/entries/en/{q}"
UA = {"User-Agent": "Mozilla/5.0 (compatible; SpokenTrainerContentBot/1.0)"}


def beijing_today() -> str:
    return datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")


def _s(v: Any) -> str:
    return "" if v is None else str(v).strip()


def clean_html(s: str) -> str:
    """去掉 <b> 等高亮标签，保留纯文本。"""
    return re.sub(r"<[^>]+>", "", s or "").strip()


def http_json(url: str, timeout: int) -> Any:
    try:
        req = request.Request(url, headers=UA, method="GET")
        with request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as exc:  # noqa: BLE001
        print(f"  [warn] 请求失败 {url[:60]}...: {exc}", file=sys.stderr)
        return None


# ---------------------------------------------------------------- 抓取源


def fetch_youdao_chunks(word: str, cat: str, timeout: int) -> list[dict]:
    """从有道抓中英对照例句。返回 0~N 条语块。"""
    data = http_json(YOUDAO.format(q=parse.quote(word)), timeout)
    if not isinstance(data, dict):
        return []
    pairs: list[dict] = []
    # 长词在 blng_sents，短词在 blng_sents_part，两处都兼容
    for field in ("blng_sents", "blng_sents_part"):
        block = data.get(field) or {}
        for sp in (block.get("sentence-pair") or []):
            if not isinstance(sp, dict):
                continue
            en = clean_html(_s(sp.get("sentence")))
            zh = clean_html(_s(sp.get("sentence-translation")))
            if en and zh and 8 <= len(en) <= 160 and len(zh) <= 200:
                pairs.append({"cat": cat, "en": en, "zh": zh, "ex": en})
    return pairs


def fetch_dictapi_chunks(word: str, cat: str, timeout: int) -> list[dict]:
    """兜底源：dictionaryapi.dev（只有英文释义，中文用占位说明）。"""
    data = http_json(DICTAPI.format(q=parse.quote(word)), timeout)
    if not isinstance(data, list) or not data:
        return []
    out: list[dict] = []
    for meaning in (data[0].get("meanings") or [])[:2]:
        for d in (meaning.get("definitions") or [])[:2]:
            en = _s(d.get("definition"))
            ex = _s(d.get("example"))
            if en and 8 <= len(en) <= 160:
                out.append({
                    "cat": cat,
                    "en": ex or en,
                    "zh": f"（英文释义）{en}",
                    "ex": ex or en,
                })
    return out


# ---------------------------------------------------------------- 合并（纯函数）


def _norm(s: str) -> str:
    return re.sub(r"[\s，。,.!！?？'\"…—-]", "", _s(s).lower())


def merge_pack(pack: dict, fresh_chunks: list[dict], label: str) -> dict:
    out = json.loads(json.dumps(pack))
    out["chunks"] = list(pack.get("chunks") or [])
    out["dialogues"] = list(pack.get("dialogues") or [])
    out["topics"] = list(pack.get("topics") or [])

    seen = {_norm(c.get("en", "")) for c in out["chunks"] if isinstance(c, dict)}
    added = []
    for c in fresh_chunks:
        key = _norm(c["en"])
        if key and key not in seen:
            seen.add(key)
            added.append(c)
    out["chunks"] = added + out["chunks"]  # 新语块插最前

    if not out["chunks"] or not out["dialogues"] or not out["topics"]:
        raise ValueError("合并后 chunks/dialogues/topics 存在空数组，拒绝写入")

    try:
        v = int(pack.get("version", 0))
    except (TypeError, ValueError):
        v = 0
    out["version"] = v + 1
    out["updatedAt"] = beijing_today()
    out["note"] = f"{label} · 新增语块{len(added)}"
    if not added:
        raise ValueError("本次抓取内容与已有内容完全重复，未产生更新")
    return out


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
    try:
        words_per = max(1, int(os.environ.get("WORDS_PER_RUN", "10")))
    except ValueError:
        words_per = 10
    try:
        timeout = int(os.environ.get("TIMEOUT", "20"))
    except ValueError:
        timeout = 20

    root = Path(os.environ.get("GITHUB_WORKSPACE", Path.cwd()))
    p = Path(os.environ.get("CONTENT_FILE", ""))
    content_path = p if p.is_absolute() else root / (str(p) if str(p) else "content.json")
    if not content_path.exists():
        print(f"ERROR: 找不到 {content_path}", file=sys.stderr)
        return 2
    with content_path.open("r", encoding="utf-8") as f:
        pack = json.load(f)
    if not isinstance(pack, dict):
        print("ERROR: content.json 顶层不是对象", file=sys.stderr)
        return 2

    try:
        version = int(pack.get("version", 1))
    except (TypeError, ValueError):
        version = 1
    # 按版本轮换起点，每周抓不同的词
    start = (version * words_per) % len(WORD_BANK)
    picked = [WORD_BANK[(start + i) % len(WORD_BANK)] for i in range(words_per)]
    print(f"本期 v{version} · 抓取 {words_per} 个词: {', '.join(w for w, _ in picked)}")

    fresh: list[dict] = []
    for word, cat in picked:
        chunks = fetch_youdao_chunks(word, cat, timeout)
        if not chunks:
            chunks = fetch_dictapi_chunks(word, cat, timeout)
        print(f"  {word}: {len(chunks)} 条")
        # 每个词最多取 2 条，避免单一词刷屏
        fresh.extend(chunks[:2])

    if not fresh:
        raise ValueError("所有数据源均未返回内容，本次不更新")

    new_pack = merge_pack(pack, fresh, label=f"公开词源 · 第{version + 1}期")
    atomic_write(content_path, new_pack)
    print(f"OK: 写入 {content_path}  v{version} -> v{new_pack['version']}  {new_pack['note']}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
