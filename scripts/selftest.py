#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地自测：用假数据验证解析 / 校验 / 合并 / 去重逻辑，无需 API Key。"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import generate_content as g  # noqa: E402


def main():
    pack = {
        "version": 1, "updatedAt": "2026-12-13", "note": "内置内容",
        "chunks": [{"cat": "c1", "en": "Let me think for a sec.", "zh": "让我想一下", "ex": "..."}],
        "dialogues": [{"title": "old", "scene": "s", "lines": [{"sp": "A", "en": "Hi", "zh": "嗨"}]}],
        "topics": [{"lv": 1, "q": "Old topic?", "h": "hint"}],
        "phases": [], "pronTips": [], "shadowSteps": [],
    }

    # 1) 代码块包裹的 JSON 也能解析
    fake_llm_output = """```json
    {"chunks":[{"cat":"测试","en":"That's a good question.","zh":"好问题","ex":"..."}],
     "topics":[{"lv":2,"q":"New topic?","h":"hint"}],
     "dialogues":[{"title":"new dialogue","scene":"scene","lines":[{"sp":"A","en":"Hello","zh":"你好"}]}]}
    ```"""
    raw = g.extract_json(fake_llm_output)
    assert isinstance(raw, dict) and "chunks" in raw, "extract_json 失败"
    print("[1/5] JSON 解析（含代码块）: OK")

    # 2) 规范化：过滤非法条目、补默认字段
    gen = g.normalize_generated(raw)
    assert len(gen["chunks"]) == 1 and gen["chunks"][0]["en"] == "That's a good question."
    assert gen["topics"][0]["lv"] in (1, 2, 3)
    assert gen["dialogues"][0]["lines"][0]["sp"] == "A"
    print("[2/5] 规范化与默认值: OK")

    # 3) 合并：新语块插到最前、版本 +1、三数组非空
    merged = g.merge_pack(pack, gen, note_prefix="测试")
    assert merged["version"] == 2, "版本未递增"
    assert merged["chunks"][0]["en"] == "That's a good question.", "新语块未插到前面"
    assert len(merged["chunks"]) == 2
    assert all(merged[k] for k in ("chunks", "dialogues", "topics"))
    print("[3/5] 合并与版本递增: OK")

    # 4) 去重：完全重复的内容不产生更新，应抛错
    dup = g.normalize_generated({"chunks": [{"cat": "c", "en": "let me think for a sec", "zh": "x"}],
                                 "topics": [{"q": "old topic?", "lv": 1}],
                                 "dialogues": [{"title": "old", "lines": [{"en": "Hi"}]}]})
    try:
        g.merge_pack(pack, dup)
        assert False, "重复内容应当被拒绝"
    except ValueError:
        pass
    print("[4/5] 去重与重复保护: OK")

    # 5) 护栏：合并后若有空数组应拒绝写入
    try:
        g.merge_pack({"version": 1, "chunks": [], "dialogues": [{"title": "x", "lines": [{"en": "a"}]}],
                      "topics": [{"q": "q"}]},
                     {"chunks": [], "topics": [], "dialogues": []})
        assert False, "空数组应当被拒绝"
    except ValueError:
        pass
    print("[5/5] 空数组护栏: OK")

    print("\n全部自测通过 ✅")


if __name__ == "__main__":
    main()
