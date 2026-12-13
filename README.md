# 口语训练台 · 自动内容更新（GitHub Actions）

让学习内容**每周自动生成、自动发布**，App 只需点「检查更新」就能拿到新内容，全程不用重新编译 APK。

```
大模型 API ──生成──> content.json ──Pages发布──> 网址 ──App拉取──> 新内容
        ▲                  ▲
   每周一自动跑        workflow 自动提交
```

本目录可以直接整个拷进一个新仓库作为仓库根目录。

---

## 目录结构

```
content-automation/            ← 把这个目录的内容作为新仓库的根目录
├── content.json              ← 内容包（workflow 每周会改写它）
├── .github/workflows/
│   └── update-content.yml    ← 定时 + 手动触发的 workflow
└── scripts/
    ├── generate_content.py    ← 生成脚本（零第三方依赖）
    └── selftest.py            ← 本地自测（可选）
```



---

## 第一步：创建 GitHub 仓库

1. 打开 <https://github.com/new>，登录你的账号。
2. 填写仓库名，例如 `spoken-content`（记住这个名字，后面拼网址要用）。
3. 选择 **Public**（公开）。因为 App 要直接访问 JSON，私有仓库需要鉴权，不适合。
4. **不要**勾选 "Add a README file" 等任何初始化选项，先建一个空仓库。
5. 点 **Create repository**。

## 第二步：上传本目录的文件

在新建的仓库页面选择 "upload files"，把 `content-automation/` 里的**全部内容**（包括隐藏的 `.github` 文件夹）上传到仓库根目录。

> 提示：如果看不到 `.github` 文件夹，用命令行更稳妥（在本目录执行）：
>
> ```bash
> git init
> git add -A
> git commit -m "init content"
> git branch -M main
> git remote add origin https://github.com/<你的用户名>/spoken-content.git
> git push -u origin main
> ```
>
> 需要本机装了 Git 并登录过 GitHub。网页上传也行，但要确保 `.github` 目录一起传上去。

## 第三步：开启 GitHub Pages（把 JSON 变成网址）

1. 仓库页面顶部点 **Settings**。
2. 左侧栏点 **Pages**。
3. "Build and deployment" → Source 选 **Deploy from a branch**。
4. Branch 选 **`main`**，目录选 **`/ (root)`**，点 **Save**。
5. 等 1-2 分钟刷新，页面顶部会出现你的站点地址，形如：  
   `https://<你的用户名>.github.io/spoken-content/`
6. 那么内容地址就是：
   ```
   https://<你的用户名>.github.io/spoken-content/content.json
   ```
   浏览器打开它，能看到 JSON 原文就成功了。

## 第四步：配置大模型 Key（Secret）

workflow 需要一个大模型 API Key 来生成内容，用小号、设额度上限更安全。

1. 仓库 **Settings → Secrets and variables → Actions**。
2. 点 **New repository secret**，添加：
   | Name           | Value         | 必填                  |
   | -------------- | ------------- | ------------------- |
   | `LLM_API_KEY`  | 你的大模型 API Key | ✅ 必填                |
   | `LLM_BASE_URL` | 接口地址，见下表      | 选填，默认 DeepSeek      |
   | `LLM_MODEL`    | 模型名，见下表       | 选填，默认 deepseek-chat |
3. 常用服务商配置（都用 OpenAI 兼容接口，填对应两行即可）：
   | 服务商                 | LLM_BASE_URL                                        | LLM_MODEL        |
   | ------------------- | --------------------------------------------------- | ---------------- |
   | **DeepSeek**（默认，便宜） | `https://api.deepseek.com/v1`                       | `deepseek-chat`  |
   | 通义千问                | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus`      |
   | 月之暗面 Kimi           | `https://api.moonshot.cn/v1`                        | `moonshot-v1-8k` |
   | OpenAI              | `https://api.openai.com/v1`                         | `gpt-4o-mini`    |
   > 用 DeepSeek 的话，`LLM_BASE_URL` 和 `LLM_MODEL` 可以不填，脚本有默认值，只需加 `LLM_API_KEY` 一个 Secret。
4. （可选）在 **Variables** 标签页加 `NEW_CHUNKS`（每次新增语块数，默认 8）、`NEW_TOPICS`（话题数，默认 3），控制每次生成量。

## 第五步：先手动跑一次测试

1. 仓库顶部点 **Actions** 标签。
2. 左侧选 **「每周更新口语训练内容」**。
3. 右侧点 **Run workflow** → 选 `main` → **Run workflow**。
4. 等几十秒到几分钟，点进去看日志。成功的话最后会显示：
   ```
   OK: 已写入 content.json  v1 -> v2  本周主题「...」 · 新增语块8 / 话题3 / 对话1
   校验通过: v2, chunks=38, dialogues=5, topics=18
   ```
5. 回到仓库，刷新 `content.json`，会看到 `version` 变成 2、多了一批新语块。
6. 等 1-2 分钟（Pages 更新有延迟），用浏览器打开第三步那个 `content.json` 网址，确认版本号已是 2。

## 第六步：App 里填上地址

1. 打开口语训练台 App → **内容更新** Tab。
2. 内容源地址填第三步得到的网址：  
   `https://<你的用户名>.github.io/spoken-content/content.json`
3. 点 **保存地址** → **检查更新**。
4. 提示「已更新到 v2 · ...」即成功。打开语块库能看到新内容已插在最前面。
5. 以后每周一 workflow 自动跑，你只要偶尔打开 App 点一下「检查更新」即可。

---

## 工作机制说明

- **触发**：每周一 00:00 UTC（北京时间周一 08:00）自动跑；也可随时手动触发。
- **主题轮换**：内置 20 个焦点主题，按版本号轮换，每次生成侧重不同场景，避免内容重复。
- **去重**：按英文句子 / 话题问题 / 对话标题归一化去重，生成重复内容时脚本会拒绝写入，不会产生无意义版本。
- **安全护栏**：
  - 生成失败、API 报错、JSON 非法 → 脚本非零退出，workflow 失败，**原 content.json 不会被破坏**。
  - 合并后 `chunks / dialogues / topics` 任一为空 → 拒绝写入。
  - 原子写入（临时文件 + `os.replace`），不会出现写一半的损坏文件。
- **开销**：每周一次、每次约几百到几千 token，DeepSeek 下费用几乎可忽略（每月几分钱量级）。

## 常见问题

**Q：定时任务到点没跑？**  
GitHub 对免费仓库的定时任务有几分钟队列延迟，属正常。另外，如果仓库 **60 天没有任何提交**，定时会被自动暂停，此时随便 push 一次或手动跑一次即可恢复。

**Q：手动跑成功，但 App 检查更新说「已是最新」？**  
Pages 发布有 1-2 分钟缓存延迟。等一会儿，或强制刷新（App 里「强制刷新」忽略版本号）。

**Q：API Key 会泄露吗？**  
不会。Secret 在 GitHub 加密存储，日志里自动打码。建议给 Key 设消费上限，进一步降低风险。

**Q：想把更新频率改掉？**  
编辑 `.github/workflows/update-content.yml` 里的 `cron`。语法是 `分 时 日 月 周`（UTC），例如每天北京时间 08:00 是 `0 0 * * *`。

**Q：内容会无限增长吗？**  
会缓慢增长（每周 +8 语块左右）。跑一年约 +400 条，JSON 仍然很小（几百 KB），App 完全无压力。想控制规模可以调小 `NEW_CHUNKS`，或在脚本里加裁剪逻辑。
