import asyncio
import json
import logging
import uuid

import websockets
from telegram import Bot, Update
from telegram.ext import Application, MessageHandler, filters

from config import AGENTS, USERNAME_TO_AGENT, BOTID_TO_AGENT, GATEWAY_URL, GATEWAY_TOKEN

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")
log = logging.getLogger("router")


async def call_agent(agent_id: str, message: str, session_key: str) -> str:
    """Connect to OpenClaw gateway and run an agent, return the final response text."""
    async with websockets.connect(GATEWAY_URL, max_size=50 * 1024 * 1024) as ws:
        # Handshake
        await ws.send(json.dumps({
            "type": "req", "id": "1", "method": "connect",
            "params": {
                "minProtocol": 3, "maxProtocol": 3,
                "client": {"id": "router", "version": "1.0.0", "platform": "macos", "mode": "operator"},
                "role": "operator", "scopes": ["operator.read", "operator.write"],
                "auth": {"token": GATEWAY_TOKEN},
            }
        }))
        hello = json.loads(await ws.recv())
        if hello.get("type") != "hello-ok":
            raise RuntimeError(f"Handshake failed: {hello}")

        # Send agent.run
        req_id = str(uuid.uuid4())[:8]
        await ws.send(json.dumps({
            "type": "req", "id": req_id, "method": "agent.run",
            "params": {
                "message": message,
                "agentId": agent_id,
                "sessionKey": session_key,
                "idempotencyKey": str(uuid.uuid4()),
            }
        }))

        # Collect response: wait for res frame and final chat.event
        final_text = None
        while True:
            raw = await asyncio.wait_for(ws.recv(), timeout=300)
            frame = json.loads(raw)

            if frame.get("type") == "res" and frame.get("id") == req_id:
                if not frame.get("ok"):
                    err = frame.get("error", {})
                    raise RuntimeError(f"agent.run error: {err.get('message', err)}")

            if frame.get("type") == "event" and frame.get("event") == "chat.event":
                payload = frame.get("payload", {})
                if payload.get("state") == "final":
                    msg = payload.get("message", {})
                    final_text = msg.get("content", "")
                    break
                if payload.get("state") == "error":
                    raise RuntimeError(f"Agent error: {payload}")
                if payload.get("state") == "aborted":
                    return "(aborted)"

        return final_text or ""


def extract_mention_target(update: Update) -> str | None:
    """Extract the first @bot mention from message entities, return agent_id or None."""
    msg = update.message
    if not msg or not msg.entities:
        return None
    for ent in msg.entities:
        if ent.type == "mention":
            username = msg.text[ent.offset + 1: ent.offset + ent.length].lower()
            if username in USERNAME_TO_AGENT:
                return USERNAME_TO_AGENT[username]
    return None


def make_handler(owner_agent_id: str):
    """Create a message handler for a specific bot."""

    async def handle(update: Update, context):
        msg = update.message
        if not msg or not msg.text:
            return

        # Determine target agent
        mentioned = extract_mention_target(update)
        if mentioned:
            target = mentioned
        else:
            # No mention - only respond if this is a direct reply to this bot,
            # or a private chat. In groups without mention, ignore.
            chat_type = msg.chat.type
            if chat_type in ("group", "supergroup"):
                # Check if replying to this bot
                if msg.reply_to_message and msg.reply_to_message.from_user:
                    reply_bot_id = msg.reply_to_message.from_user.id
                    if str(reply_bot_id) in BOTID_TO_AGENT:
                        target = BOTID_TO_AGENT[str(reply_bot_id)]
                    else:
                        return
                else:
                    return
            else:
                target = owner_agent_id

        # Build session key from chat
        session_key = f"tg-router-{msg.chat.id}"

        # Strip @mention from message text for cleaner input
        text = msg.text
        for ent in (msg.entities or []):
            if ent.type == "mention":
                mention_text = msg.text[ent.offset: ent.offset + ent.length]
                text = text.replace(mention_text, "").strip()

        if not text:
            text = "你好"

        log.info(f"[{owner_agent_id}] chat={msg.chat.id} -> agent={target}: {text[:80]}")

        try:
            reply = await call_agent(target, text, session_key)
        except Exception as e:
            log.error(f"Agent call failed: {e}")
            reply = f"(error: {e})"

        # Send reply using the TARGET agent's bot
        target_token = AGENTS[target]["token"]
        target_bot = Bot(token=target_token)
        await target_bot.send_message(
            chat_id=msg.chat.id,
            text=reply[:4096],
            reply_to_message_id=msg.message_id,
        )

    return handle


async def main():
    apps = []
    for agent_id, info in AGENTS.items():
        app = Application.builder().token(info["token"]).build()
        app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, make_handler(agent_id)))
        apps.append((agent_id, app))

    # Initialize all apps and record bot IDs
    for agent_id, app in apps:
        await app.initialize()
        bot_info = await app.bot.get_me()
        BOTID_TO_AGENT[str(bot_info.id)] = agent_id
        log.info(f"Bot @{bot_info.username} (id={bot_info.id}) -> agent={agent_id}")

    # Start polling for all bots
    for agent_id, app in apps:
        await app.updater.start_polling(drop_pending_updates=True)
        await app.start()

    log.info(f"Router running with {len(apps)} bots. Press Ctrl+C to stop.")

    # Keep running
    stop_event = asyncio.Event()
    try:
        await stop_event.wait()
    except asyncio.CancelledError:
        pass
    finally:
        for agent_id, app in apps:
            await app.updater.stop()
            await app.stop()
            await app.shutdown()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        log.info("Shutting down.")
