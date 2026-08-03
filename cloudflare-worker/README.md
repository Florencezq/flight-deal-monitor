# Cloudflare 定时触发器

这个 Worker 使用 Cron Trigger 调用 GitHub 的 `workflow_dispatch` 接口。它不保存机票、Telegram 或 Travelpayouts 凭证。

## 运行状态

监控目前暂停，`wrangler.jsonc` 中没有启用 Cron Trigger。

恢复时使用 UTC Cron `7 */2 * * *`，即每 2 小时一次、全天运行。Cloudflare 的 Cron 配置部署后最多需要约 15 分钟传播；同时需要重新启用 GitHub Actions 工作流。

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
