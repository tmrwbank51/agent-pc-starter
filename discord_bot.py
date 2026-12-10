"""Official Discord bot interface for agent-pc-starter.

This uses a real Discord bot account, not a personal-account selfbot.
Run: python discord_bot.py
"""
from __future__ import annotations

import os
from pathlib import Path

import discord

from agent_core import Agent, load_dotenv_file

BASE = Path(__file__).resolve().parent
load_dotenv_file(BASE / ".env")

TOKEN = os.getenv("DISCORD_BOT_TOKEN", "")
ALLOWED_CHANNELS = {
    int(x.strip())
    for x in os.getenv("ALLOWED_CHANNEL_IDS", "").split(",")
    if x.strip().isdigit()
}

intents = discord.Intents.default()
intents.message_content = True
client = discord.Client(intents=intents)
agents = {}


def get_agent(key: str) -> Agent:
    if key not in agents:
        agents[key] = Agent(BASE)
    return agents[key]


@client.event
async def on_ready():
    print(f"Discord bot online sebagai {client.user}")


@client.event
async def on_message(message: discord.Message):
    if message.author.bot:
        return
    if ALLOWED_CHANNELS and message.channel.id not in ALLOWED_CHANNELS:
        return

    is_dm = isinstance(message.channel, discord.DMChannel)
    mentioned = client.user in message.mentions if client.user else False
    if not is_dm and not mentioned:
        return

    text = message.content
    if client.user:
        text = text.replace(f"<@{client.user.id}>", "").replace(f"<@!{client.user.id}>", "")
    text = text.strip() or "halo"

    agent = get_agent(str(message.channel.id))
    async with message.channel.typing():
        # Approval actions are disabled from Discord; use local web UI for write/shell.
        result = agent.respond(text, allow_approval=False)

    reply = result.get("message", "(kosong)")
    for i in range(0, len(reply), 1900):
        await message.reply(reply[i : i + 1900], mention_author=False)


if __name__ == "__main__":
    if not TOKEN:
        raise SystemExit("DISCORD_BOT_TOKEN belum diisi di .env")
    client.run(TOKEN)
