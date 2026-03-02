import json

with open("/Users/weiwei/.openclaw/openclaw.json") as f:
    _cfg = json.load(f)

GATEWAY_PORT = _cfg["gateway"]["port"]
GATEWAY_TOKEN = _cfg["gateway"]["auth"]["token"]
GATEWAY_URL = f"ws://127.0.0.1:{GATEWAY_PORT}"

# Build agent map from openclaw.json telegram accounts
_accounts = _cfg["channels"]["telegram"]["accounts"]

# agent_id -> {token, username, name}
AGENTS = {}
# bot_username (lowercase) -> agent_id
USERNAME_TO_AGENT = {}
# bot_id -> agent_id  (filled at runtime by router)
BOTID_TO_AGENT = {}

for agent_id, acct in _accounts.items():
    AGENTS[agent_id] = {
        "token": acct["botToken"],
        "name": acct["name"],
    }

# Hardcoded usernames from Telegram API (stable)
_USERNAMES = {
    "squirrel": "Squirrel_Agent_Bot",
    "raccoon": "Raccoon_Agent_Bot",
    "sloth": "Sloth2_Agent_Bot",
    "capybara": "Capybara2_Agent_Bot",
}

for agent_id, username in _USERNAMES.items():
    if agent_id in AGENTS:
        AGENTS[agent_id]["username"] = username
        USERNAME_TO_AGENT[username.lower()] = agent_id
