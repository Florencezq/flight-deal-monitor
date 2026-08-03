# 低价机票 Telegram 监控器

每 15 分钟在云端执行一次，分批扫描未来 180 天内从杭州、上海及周边机场出发的单程经济舱。程序按目的地区域采用不同的每人价格门槛，通过 Telegram Bot 推送，并要求用户在下单前复核实时价格和座位。

## 已落实的需求

- 出发优先级：杭州萧山 > 上海浦东/虹桥 > 宁波/义乌 > 南京/温州/无锡/台州。
- 国内、国际目的地均不限；HGH、SHA、PVG 每 15 分钟都扫描，其他机场每轮轮换一个。
- Travelpayouts / Aviasales Data API 同时查询中国、美国和新加坡市场，发现任意目的地的近期缓存低价。
- 飞猪官方 FlyAI 同时搜索可跳转预订的机票结果；正式 API Key 可提高调用额度和结果完整度，未配置时自动使用体验模式。
- 单程每人门槛：大陆 ¥300；港澳台、日韩、东南亚 ¥600；其他亚洲、大洋洲 ¥1200；欧洲、非洲、美洲 ¥2000。
- 目的地区域依据 Travelpayouts 的机场和城市国家字典识别，字典在运行状态中缓存 7 天。
- Telegram 航线同时显示地名和 IATA 代码；常见目的地显示中文名，其余目的地至少显示 Travelpayouts 提供的英文地名。
- 两人估算总价按符合所属区域门槛的单人价乘以 2 展示。
- 行李、两张座位和最终含税结算价均标注为“下单前确认”。
- 同一具体航班成功发送后永久不再重复发送；Telegram 发送失败时不记为已发送，后续仍会重试。
- 候选航线默认 3 小时复核一次，以控制免费 API 用量；每轮最多复核 4 个候选，并优先保证四个价格区域各有一个复核名额。
- 另行专项监控 2026-10-01 至 2026-10-05 杭州到罗马的单程票；每轮查询五天中的最低缓存价，但同一具体航班只发送一次，无结果时不发送，不受普通 10 月排除和区域价格门槛影响。
- 查询与通知密钥放在 GitHub Secrets；Cloudflare Worker 使用的 GitHub 令牌放在 Cloudflare Secret，均不写进代码或配置文件。

## 必须知道的边界

这不是对携程、飞猪、同程页面进行网页爬取的程序。飞猪结果通过其官方 FlyAI 开放平台获得；航空价格接口仍不可能免费、合法且完整覆盖所有中国 OTA：

- Travelpayouts 价格来自 Aviasales 用户最近搜索形成的缓存，通常保存 2–7 天，不是实时库存。
- FlyAI 返回飞猪搜索价格和预订跳转链接，但付款前仍需确认实时库存、含税总价、行李和退改规则。
- 飞猪推广者计划目前不对交通类商品分佣；机票结果可以搜索和导流，但不能依靠机票订单获得佣金。
- 推送不代表当前仍有两张票，也不能保证付款页最终含税价仍符合所属区域门槛。
- 青年/学生专享价不一定进入公开缓存，程序不会伪装学生身份。
- 推送中的 Aviasales 和 Google Flights 链接只用于人工复核；付款前必须检查两名成人总价、座位、行李和退改规则。

代码已做成可扩展结构。以后取得 Skyscanner、航司或其他正规 API 权限后，可在 `src/flight_monitor/providers/` 增加数据源，不需要重写通知和去重逻辑。

## 免费云端方案

监控程序由 Cloudflare Worker Cron Trigger 定时唤醒 GitHub Actions，全天在每小时第 7、22、37、52 分钟执行一次。GitHub Actions 自身不再配置 `schedule`，避免重复运行；仍可随时在 Actions 页面手动触发。

## 第一步：申请凭证

### 1. Telegram Bot Token

1. 在 Telegram 中打开 [@BotFather](https://t.me/BotFather)。
2. 发送 `/newbot`，按照提示创建机器人。
3. 复制 BotFather 返回的 Bot Token，记为 `TELEGRAM_BOT_TOKEN`。
4. 不要把 Token 写入代码、配置文件或公开仓库。

### 2. Telegram Chat ID

1. 先向新建的机器人发送一条消息；如果接收目标是群组，则先把机器人加入群组并发送一条消息。
2. 在浏览器中打开 `https://api.telegram.org/bot<你的Token>/getUpdates`。
3. 从返回结果的 `message.chat.id` 读取 Chat ID，记为 `TELEGRAM_CHAT_ID`。群组 Chat ID 通常为负数。
4. 如果向频道推送，需要把机器人设为频道管理员，并使用频道的 Chat ID 或 `@channel_username`。

### 3. Travelpayouts 低价发现

1. 注册 [Travelpayouts](https://www.travelpayouts.com/)。
2. 打开开发者/API 页面申请 Data API token。
3. 记为 `TRAVELPAYOUTS_TOKEN`。

这是运行价格发现所必需的 token。

### 4. 飞猪 FlyAI（推荐）

1. 登录[飞猪 AI 开放平台](https://flyai.open.fliggy.com/)。
2. 在控制台申请正式 API Key，记为 `FLYAI_API_KEY`。
3. 未申请时程序仍可使用体验模式，但搜索结果和调用额度可能受限。

## 第二步：部署到 GitHub

1. 新建一个公开仓库，例如 `flight-deal-monitor`。
2. 将 `flight-deal-monitor` 目录**里面的全部文件**上传到仓库根目录；上传后应能直接看到 `README.md`、`config.json` 和 `.github`。
3. 打开仓库 `Settings → Secrets and variables → Actions`。
4. 新增以下 Repository secrets：

   - `TRAVELPAYOUTS_TOKEN`
   - `FLYAI_API_KEY`（推荐；不配置则使用体验模式）
   - `TELEGRAM_BOT_TOKEN`
   - `TELEGRAM_CHAT_ID`

5. 打开 `Actions → 低价机票监控 → Run workflow`，先勾选“只测试 Telegram 通知”。
6. Telegram 收到测试消息后，再手动运行一次正常监控。
7. 按 `cloudflare-worker/README.md` 部署 Worker 并保存最小权限的 GitHub Token；后续由 Worker 在每小时第 7、22、37、52 分钟触发工作流。

状态通过 GitHub Actions Cache 保存，不会提交到公开仓库。若缓存被平台清理，最坏结果是少量旧优惠可能重新通知一次，不影响价格判断。

## 本地测试（可选）

PowerShell：

```powershell
cd C:\path\to\flight-deal-monitor
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e .
npm install --global @fly-ai/flyai-cli@1.0.16
$env:TRAVELPAYOUTS_TOKEN="你的Token"
$env:FLYAI_API_KEY="飞猪开放平台API Key"
$env:TELEGRAM_BOT_TOKEN="BotFather 返回的Token"
$env:TELEGRAM_CHAT_ID="目标Chat ID"
python -m flight_monitor.app --test-notification
python -m flight_monitor.app --dry-run
```

正式执行：

```powershell
python -m flight_monitor.app
```

## 调整规则

编辑 `config.json`：

- `price_limits_per_adult`：各目的地区域的单程每人最高含税价。
- `airport_country_cache_file`：Travelpayouts 目的地国家字典的缓存位置。
- `days_ahead`：未来监控天数，当前为 180。
- `every_run_origins`：每轮都扫描的机场，当前为 HGH、SHA、PVG。
- `rotating_origins`：低优先级轮换机场，当前每轮扫描其中一个。
- `travelpayouts_markets`：并行查询的市场缓存，默认 `cn`、`us`、`sg`。
- `flyai_enabled`：是否启用飞猪 FlyAI 搜索。
- `flyai_command`：FlyAI CLI 命令名，默认 `flyai`。
- `excluded_departure_months`：普通监控不推送的出发月份，格式为 `YYYY-MM`。
- `special_fare_watch`：每轮查询的专项航线、目的地和日期范围。
- `notify_once_per_flight`：设为 `true` 时，同一具体航班成功发送后不再重复推送。
- `candidate_recheck_minutes`：同一路线日期的实时复核间隔。
- `max_candidates_to_verify_per_run`：每轮最多实时复核数量。

不要把任何 token 或 secret 写入 `config.json`。
