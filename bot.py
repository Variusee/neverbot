"""NeverBot — показывает количество людей в войсе на баннере сервера."""
import asyncio
import logging
import os
import time

import discord
from dotenv import load_dotenv

from render import render_banner

load_dotenv()
TOKEN = next((os.getenv(k, "").strip() for k in ("DISCORD_TOKEN", "BOT_TOKEN", "DISCORD_BOT_TOKEN", "TOKEN") if os.getenv(k, "").strip()), "")
GUILD_ID = int(os.getenv("GUILD_ID") or 0)
MIN_INTERVAL = max(10, int(os.getenv("MIN_INTERVAL") or 60))
COUNT_BOTS = (os.getenv("COUNT_BOTS") or "false").lower() in ("1", "true", "yes")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("neverbot")

intents = discord.Intents.default()
intents.guilds = True
intents.voice_states = True
client = discord.Client(intents=intents)

last_applied: dict[int, int] = {}   # guild_id -> последнее выставленное число
last_time: dict[int, float] = {}    # guild_id -> когда последний раз меняли баннер
pending: dict[int, asyncio.Task] = {}


def voice_count(guild: discord.Guild) -> int:
    n = 0
    for ch in [*guild.voice_channels, *guild.stage_channels]:
        n += sum(1 for m in ch.members if COUNT_BOTS or not m.bot)
    return n


def watched(guild: discord.Guild) -> bool:
    return not GUILD_ID or guild.id == GUILD_ID


async def apply_banner(guild: discord.Guild) -> None:
    count = voice_count(guild)
    if last_applied.get(guild.id) == count:
        return
    if "BANNER" not in guild.features:
        log.warning("%s: баннер недоступен — нужен буст-уровень 2+ (сейчас %s)", guild.name, guild.premium_tier)
        return
    data = await asyncio.to_thread(render_banner, count)
    try:
        await guild.edit(banner=data, reason=f"NeverBot: в войсе {count}")
    except discord.Forbidden:
        log.error("%s: нет права «Управление сервером» (Manage Server) у бота", guild.name)
        return
    except discord.HTTPException as e:
        log.error("%s: не удалось сменить баннер: %s", guild.name, e)
        return
    last_applied[guild.id] = count
    last_time[guild.id] = time.monotonic()
    log.info("%s: баннер обновлён → %d", guild.name, count)


async def delayed_update(guild: discord.Guild) -> None:
    """Дебаунс: ждём, пока пройдёт MIN_INTERVAL с прошлой смены, затем ставим актуальное число."""
    try:
        wait = MIN_INTERVAL - (time.monotonic() - last_time.get(guild.id, 0))
        if wait > 0:
            await asyncio.sleep(wait)
        await apply_banner(guild)
    finally:
        pending.pop(guild.id, None)


def schedule(guild: discord.Guild) -> None:
    if watched(guild) and guild.id not in pending and voice_count(guild) != last_applied.get(guild.id):
        pending[guild.id] = asyncio.create_task(delayed_update(guild))


@client.event
async def on_ready():
    log.info("Вошёл как %s (id %s)", client.user, client.user.id)
    for g in client.guilds:
        if watched(g):
            log.info("Слежу за сервером: %s (id %s, буст %s)", g.name, g.id, g.premium_tier)
            schedule(g)
    if not client.guilds:
        log.warning("Бот не добавлен ни на один сервер. Ссылка-приглашение:\n%s", invite_url())


@client.event
async def on_guild_join(guild: discord.Guild):
    schedule(guild)


@client.event
async def on_voice_state_update(member, before, after):
    if before.channel != after.channel:
        schedule(member.guild)


def invite_url() -> str:
    return discord.utils.oauth_url(client.user.id, permissions=discord.Permissions(manage_guild=True))


async def periodic_check():
    """Страховка: раз в минуту сверяем число на случай пропущенных событий."""
    await client.wait_until_ready()
    while not client.is_closed():
        await asyncio.sleep(60)
        for g in client.guilds:
            schedule(g)


async def main():
    if not TOKEN:
        raise SystemExit("Задайте Bot Token или переменную DISCORD_TOKEN в панели хостинга.")
    async with client:
        asyncio.create_task(periodic_check())
        await client.start(TOKEN)


if __name__ == "__main__":
    asyncio.run(main())
