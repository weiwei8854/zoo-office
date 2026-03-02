# OpenClaw Telegram Router

OpenClaw 多 Agent Telegram 消息路由系统，支持通过 @mention 在群组中跨 Agent 通信。

## 架构

```
Telegram Group
    ↓
Router (Python Plugin)
    ├── 解析 @mention → 路由到目标 agent
    ├── 检测 reply-to-bot → 路由到被回复的 bot 的 agent
    └── 无 @mention 的群组消息 → 忽略（避免噪音）

Router ↔ OpenClaw Gateway (WebSocket)
    └── agent.run API 调用各个 agent
```

## 功能特性

- **@mention 路由**: `@Raccoon_Agent_Bot 帮忙看下` → 小浣熊 agent 回复
- **Reply 检测**: 回复某个 bot 的消息 → 该 bot 的 agent 回复
- **群组静默**: 群组中无 @mention 的消息不触发任何 agent（避免噪音）
- **私聊支持**: 私聊任何 bot → 该 bot 的 agent 回复
- **插件集成**: 作为 OpenClaw 插件随 gateway 自动启动/停止

## 目录结构

```
.openclaw/
├── openclaw.json.template      # 配置模板（移除敏感信息）
├── extensions/
│   └── telegram-router/        # OpenClaw 插件
│       ├── index.ts            # 插件入口，spawn Python router
│       └── openclaw.plugin.json
└── router/                     # Python router 实现
    ├── config.py               # 从 openclaw.json 读取配置
    ├── router.py               # 核心路由逻辑
    ├── requirements.txt        # Python 依赖
    └── .venv/                  # Python 虚拟环境（.gitignore）
```

## 安装

### 1. 配置 OpenClaw

复制模板并填入你的配置：

```bash
cp openclaw.json.template openclaw.json
```

编辑 `openclaw.json`，填入：
- `models.providers.openai-proxy.baseUrl` - 你的 OpenAI 代理地址
- `models.providers.openai-proxy.apiKey` - API Key
- `channels.telegram.accounts.*.botToken` - 各个 Telegram bot token
- `gateway.auth.token` - Gateway 认证 token（随机生成）

### 2. 安装 Python 依赖

```bash
cd router
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

### 3. 启动 Gateway

```bash
openclaw gateway
```

Router 会作为插件自动启动。

## 配置说明

### Agent 配置

在 `openclaw.json` 中定义 4 个 agent：

```json
{
  "agents": {
    "list": [
      {"id": "squirrel", "name": "squirrel", "model": "google/gemini-3-flash-preview"},
      {"id": "raccoon", "name": "raccoon", "model": "openai-proxy/claude-opus-4-6"},
      {"id": "sloth", "name": "sloth", "model": "openai-proxy/claude-sonnet-4-5-20250929"},
      {"id": "capybara", "name": "capybara", "model": "openai-proxy/claude-sonnet-4-5-20250929"}
    ]
  }
}
```

### Telegram Bot 配置

每个 agent 绑定一个 Telegram bot：

```json
{
  "channels": {
    "telegram": {
      "accounts": {
        "squirrel": {"name": "松鼠", "botToken": "YOUR_TOKEN_1"},
        "raccoon": {"name": "小浣熊", "botToken": "YOUR_TOKEN_2"},
        "sloth": {"name": "树懒", "botToken": "YOUR_TOKEN_3"},
        "capybara": {"name": "卡皮巴拉", "botToken": "YOUR_TOKEN_4"}
      }
    }
  }
}
```

### 插件配置

禁用原生 Telegram 插件，启用 Router：

```json
{
  "plugins": {
    "entries": {
      "telegram": {"enabled": false},
      "telegram-router": {"enabled": true}
    }
  }
}
```

## 使用示例

### 群组中 @mention

```
用户: @Squirrel_Agent_Bot 你好
→ 松鼠 agent 回复

用户: @Squirrel_Agent_Bot 请 @Raccoon_Agent_Bot 帮忙看下这个问题
→ 小浣熊 agent 回复
```

### 回复 bot 消息

```
松鼠: 我是松鼠
用户: [回复松鼠的消息] 你能做什么？
→ 松鼠 agent 回复
```

### 私聊

```
用户 → 小浣熊 bot: 你好
→ 小浣熊 agent 回复
```

## 技术细节

### Router 工作流程

1. **启动**: 为每个 bot 创建独立的 polling 实例
2. **消息接收**:
   - 检查 message entities 中的 @mention
   - 检查是否回复某个 bot 的消息
   - 群组中无 @mention 且非 reply → 忽略
3. **Agent 调用**:
   - WebSocket 连接 OpenClaw Gateway
   - 发送 `agent.run` 请求，指定 agentId
   - 流式接收回复，拼接完整响应
4. **发送回复**:
   - 使用目标 agent 的 bot token 发送消息
   - reply_to_message_id 设为原消息 ID

### OpenClaw WebSocket 协议

**连接握手**:
```json
{
  "type": "req",
  "id": "1",
  "method": "connect",
  "params": {
    "minProtocol": 3,
    "maxProtocol": 3,
    "client": {"id": "router", "version": "1.0.0"},
    "role": "operator",
    "scopes": ["operator.read", "operator.write"],
    "auth": {"token": "YOUR_GATEWAY_TOKEN"}
  }
}
```

**调用 Agent**:
```json
{
  "type": "req",
  "id": "2",
  "method": "agent.run",
  "params": {
    "message": "用户消息",
    "agentId": "raccoon",
    "sessionKey": "tg-router-{chat_id}",
    "idempotencyKey": "unique-key"
  }
}
```

**响应流**:
```json
{"type": "event", "event": "chat.event", "payload": {"state": "delta", "message": {"content": "部分回复"}}}
{"type": "event", "event": "chat.event", "payload": {"state": "final", "message": {"content": "完整回复"}}}
```

## 故障排查

### Router 未启动

检查 gateway 日志：
```bash
tail -f /tmp/openclaw/openclaw-*.log | grep router
```

### Python 依赖问题

确保使用 venv 的 python：
```bash
cd router
.venv/bin/python3 -c "import websockets; print('OK')"
```

### Bot 无响应

1. 检查 bot token 是否正确
2. 确认 gateway 正在运行
3. 查看 router 日志中的错误信息

## License

MIT
