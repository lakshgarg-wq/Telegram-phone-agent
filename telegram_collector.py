"""
Collect messages from a Telegram channel/group using Telethon.
"""

import os
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.tl.types import Message

load_dotenv()


async def collect_messages(channel: str, lookback_hours: int, session_name: str, max_messages: int = 0) -> list[dict]:
    """
    Connect to Telegram and fetch messages from the specified channel/group
    within the lookback window.
    """
    api_id = os.getenv("TELEGRAM_API_ID")
    api_hash = os.getenv("TELEGRAM_API_HASH")
    phone = os.getenv("TELEGRAM_PHONE")

    if not api_id or not api_hash:
        raise ValueError("TELEGRAM_API_ID and TELEGRAM_API_HASH must be set in .env")

    session_path = Path(__file__).parent / f"{session_name}.session"
    client = TelegramClient(str(session_path), int(api_id), api_hash)

    messages = []
    cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback_hours)

    async with client:
        if not await client.is_user_authorized():
            await client.send_code_request(phone)
            code = input("Enter the Telegram verification code: ")
            await client.sign_in(phone, code)

        entity = await client.get_entity(channel)
        print(f"Collecting messages from: {entity.title if hasattr(entity, 'title') else channel}")

        count = 0
        async for msg in client.iter_messages(entity, offset_date=None, reverse=False):
            if not isinstance(msg, Message):
                continue
            if msg.date < cutoff:
                break
            if not msg.text:
                continue

            sender_name = "Unknown"
            if msg.sender:
                if hasattr(msg.sender, "first_name"):
                    sender_name = f"{msg.sender.first_name or ''} {msg.sender.last_name or ''}".strip()
                elif hasattr(msg.sender, "title"):
                    sender_name = msg.sender.title

            messages.append({
                "id": msg.id,
                "date": msg.date.isoformat(),
                "sender": sender_name,
                "text": msg.text,
            })

            count += 1
            if max_messages and count >= max_messages:
                break

    # Return chronological order
    messages.reverse()
    print(f"Collected {len(messages)} messages from the last {lookback_hours} hours.")
    return messages


def run_collector(channel: str, lookback_hours: int, session_name: str, max_messages: int = 0) -> list[dict]:
    return asyncio.run(collect_messages(channel, lookback_hours, session_name, max_messages))
