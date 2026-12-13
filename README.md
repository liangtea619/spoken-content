# 口语训练台 · 自动内容更新（GitHub Actions · 零费用版）

让学习内容**每周自动抓取、自动发布**，App 只需点「检查更新」就能拿到新内容。

- ✅ **完全免费**：不花一分钱，不需要任何 API Key、不需要大模型
- ✅ **无需编译**：App 从网址拉取，不用重新打包 APK
- ✅ **中英对照**：从公开词典抓真实双语例句，直接成语块

```
公开词典源 ──抓取──> content.json ──Pages发布──> 网址 ──App拉取──> 新内容
        ▲                  ▲
   每周一自动跑        workflow 自动提交
```

仓库已建好：https://github.com/liangtea619/spoken-content
内容源地址：**https://liangtea619.github.io/spoken-content/content.json**

---

## 它是怎么工作的

1. 仓库里内置了一份**高频口语词表**（40 个词，覆盖职场、旅行、日常、观点表达等场景）。
2. 每周一，workflow 按版本号轮换抽取 10 个词，去**有道词典公开接口**抓它们的**中英对照例句**。
3. 例句去重后插到内容包前面，`version` +1，自动提交回仓库。
4. GitHub Pages 把 `content.json` 发布成公开网址，App 拉取即可。

**数据源**（都是公开免费、无需注册）：
- 主源：有道词典 `dict.youdao.com/jsonapi`（返回中英对照例句，质量高）
- 兜底：`dictionaryapi.dev`（境外稳定的英文词典，有道不可用时使用）
- 完全没有第三方依赖，只用 Python 标准库。

## 目录结构

```
content-automation/            ← 仓库根目录
├── content.json              ← 内容包（workflow 每周改写它）
├── .github/workflows/
│   └── update-content.yml    ← 定时 + 手动触发的 workflow
└── scripts/
    ├── generate_content.py    ← 抓取生成脚本（零依赖、零费用）
    └── selftest.py            ← 自测脚本
```

---

## 日常使用（基本不用操作）

- **自动**：每周一北京时间 08:00 自动跑一次，你什么都不用做。
- **手动**：想立刻更新，去仓库 **Actions** 页 → 选「每周更新口语训练内容」→ **Run workflow**。
- **App 端**：隔段时间打开训练台 → 「内容更新」Tab → 填一次内容源地址 → 点「检查更新」。

内容源地址（填一次即可）：
```
https://liangtea619.github.io/spoken-content/content.json
```

## 调节更新量

在仓库 **Settings → Secrets and variables → Actions → Variables** 标签加一个变量：

| 变量名 | 说明 | 默认 |
| --- | --- | --- |
| `WORDS_PER_RUN` | 每次抓取多少个词（每个词约 2 条例句） | `10` |

比如设成 `5` 则每周新增约 10 条语块，设成 `20` 则约 40 条。

想改词表？编辑 `scripts/generate_content.py` 顶部的 `WORD_BANK` 列表，格式是 `("单词", "分类")`。

想改更新时间？编辑 workflow 里的 `cron`（UTC 时间），例如每天北京时间 08:00 是 `0 0 * * *`。

## 本地测试

```bash
cd scripts
python selftest.py           # 离线逻辑自测（5 项）
python selftest.py --online  # 加联网抓取测试
python generate_content.py   # 需先设 CONTENT_FILE 指向一个 content.json 副本
```

## 安全护栏

- 抓取失败 / 数据源异常 → 脚本非零退出，**不动原 content.json**。
- 合并后 `chunks / dialogues / topics` 任一为空 → 拒绝写入。
- 去重后无新内容 → 不产生空版本。
- 原子写入（临时文件 + `os.replace`），不会出现写一半的损坏文件。

## 常见问题

**Q：定时任务没跑？**
GitHub 免费仓库的定时任务有几分钟队列延迟，正常。另外仓库 **60 天无提交**会暂停定时任务，手动跑一次或 push 一下即可恢复。

**Q：App 说「已是最新」？**
Pages 发布有 1-2 分钟缓存延迟，等一会儿或点「强制刷新」。

**Q：抓到的例句质量如何？**
来自有道词典的真实语料库，都是完整地道句子，带中文翻译。每个词最多取 2 条，避免刷屏。

**Q：内容会无限增长吗？**
会缓慢增长（每周约 +20 条）。跑一年约 +1000 条，JSON 几百 KB，App 无压力。想减速就调小 `WORDS_PER_RUN`。
