# Cloudflare 定时触发器

这个 Worker 使用 Cron Trigger 调用 GitHub 的 `workflow_dispatch` 接口。它不保存机票、Telegram 或 Travelpayouts 凭证。

## 运行时间

Cron 使用 UTC：`7,22,37,52 0-16,23 * * *`。

对应北京时间每天 07:07 至次日 00:52，每 15 分钟一次；01:00–06:59 暂停。Cloudflare 的 Cron 配置部署后最多需要约 15 分钟传播。

## GitHub Token

创建 Fine-grained personal access token：

1. Repository access 只选择 `Florencezq/flight-deal-monitor`。
2. Repository permissions 只授予 `Actions: Read and write`。
3. 不要把 Token 写入代码、`wrangler.jsonc`、命令参数或 GitHub 仓库。

在此目录执行：

```bash
npm install
npx wrangler secret put GITHUB_TOKEN
npm run check
npm run deploy
```

`wrangler secret put` 会安全地提示输入 Token。Worker 已声明 `GITHUB_TOKEN` 为必需 Secret；未设置时部署会失败。
