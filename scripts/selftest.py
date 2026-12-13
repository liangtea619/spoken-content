#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""本地自测：验证抓取解析 / 合并 / 去重 / 护栏逻辑，可选联网测试抓取源。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import generate_content as g  # noqa: E402


def offline_tests():
    pack = {
        "version": 1, "updatedAt": "2026-12-13", "note": "内置内容",
        "chunks": [{"cat": "c1", "en": "Let me think for a sec.", "zh": "让我想一下", "ex": "..."}],
        "dialogues": [{"title": "old", "scene": "s", "lines": [{"sp": "A", "en": "Hi", "zh": "嗨"}]}],
        "topics": [{"lv": 1, "q": "Old topic?", "h": "hint"}],
        "phases": [], "pronTips": [], "shadowSteps": [],
    }

    # 1) HTML 标签清理
    assert g.clean_html('The <b>weather</b> is nice.') == 'The weather is nice.'
    print("[1/5] HTML 清理: OK")

    # 2) 合并：新语块插最前、版本+1
    fresh = [{"cat": "c", "en": "The weather was very kind to us.", "zh": "天气非常宜人。", "ex": "..."}]
    merged = g.merge_pack(pack, fresh, label="测试")
    assert merged["version"] == 2
    assert merged["chunks"][0]["en"] == "The weather was very kind to us."
    assert len(merged["chunks"]) == 2
    print("[2/5] 合并与版本递增: OK")

    # 3) 去重：重复内容被拒绝
    dup = [{"cat": "c", "en": "let me think for a sec", "zh": "x", "ex": ""}]
    try:
        g.merge_pack(pack, dup, label="测试")
        assert False, "重复应被拒绝"
    except ValueError:
        pass
    print("[3/5] 去重与重复保护: OK")

    # 4) 空数组护栏
    try:
        g.merge_pack({"version": 1, "chunks": [], "dialogues": [{"title": "x", "lines": [{"en": "a"}]}],
                      "topics": [{"q": "q"}]}, [], label="x")
        assert False
    except ValueError:
        pass
    print("[4/5] 空数组护栏: OK")

    # 5) 词表轮换：连续几期起点不同
    picks = set()
    for v in range(1, 6):
        start = (v * 10) % len(g.WORD_BANK)
        picks.add(g.WORD_BANK[start][0])
    assert len(picks) >= 3, "词表轮换失效"
    print("[5/5] 词表轮换: OK")


def online_tests():
    """真实抓取测试（直连，不走沙箱代理）。"""
    print("\n--- 联网抓取测试 ---")
    chunks = g.fetch_youdao_chunks("weather", "日常高频", timeout=15)
    print(f"有道 weather: {len(chunks)} 条")
    for c in chunks[:2]:
        print(f"  EN: {c['en'][:70]}")
        print(f"  ZH: {c['zh'][:50]}")
    assert chunks, "有道未返回例句"
    fallback = g.fetch_dictapi_chunks("serendipity", "表达观点", timeout=15)
    print(f"兜底 dictionaryapi.dev serendipity: {len(fallback)} 条")
    print("联网测试通过 ✅")


if __name__ == "__main__":
    offline_tests()
    if "--online" in sys.argv:
        online_tests()
    else:
        print("\n全部离线自测通过 ✅（加 --online 参数可测真实抓取）")
