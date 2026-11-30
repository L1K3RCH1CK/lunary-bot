"""Счётчики участников и ботов в категории статистики.

Discord ограничивает переименование канала: 2 раза за 10 минут на канал.
Поэтому обновляем по тику (по умолчанию 10 минут) и только если число изменилось.

ID каналов можно переопределить переменными окружения:
    STATS_CHANNEL_ALL, STATS_CHANNEL_MEMBERS, STATS_CHANNEL_BOTS
"""
from __future__ import annotations

import asyncio
import os

import discord

from common import OUT

STATE = OUT / "stats_channels.json"

UPDATE_SECONDS = int(os.environ.get("STATS_UPDATE_SECONDS", "600") or 600)

TEMPLATES = {
    "all": "👥・ʙᴄᴇɢᴏ: {n}",
    "members": "🙋・ᴧюдᴇй: {n}",
    "bots": "🤖・бᴏᴛᴏʙ: {n}",
}

DEFAULTS = {
    "all": "1567496782949384264",
    "members": "1567496787659591781",
    "bots": "1567496791568678982",
}


def channel_ids() -> dict[str, int]:
    """Channel IDs from env, falling back to the defaults baked in at deploy time."""
    result: dict[str, int] = {}
    for key, default in DEFAULTS.items():
        raw = os.environ.get(f"STATS_CHANNEL_{key.upper()}", default).strip()
        if raw.isdigit():
            result[key] = int(raw)
    return result


def counts(guild: discord.Guild) -> dict[str, int]:
    """(всего, людей, ботов). Считаем по кэшу участников, он полный после chunk()."""
    bots = sum(1 for m in guild.members if m.bot)
    total = guild.member_count or len(guild.members)
    return {"all": total, "members": max(total - bots, 0), "bots": bots}


async def update_once(client: discord.Client, gid: int | None) -> dict[str, int] | None:
    guild = client.get_guild(gid) if gid else (client.guilds[0] if client.guilds else None)
    if guild is None:
        return None

    # Без полного кэша участников число ботов будет занижено.
    if not guild.chunked:
        try:
            await guild.chunk()
        except discord.HTTPException as exc:
            print(f"stats: chunk failed {exc.status}", flush=True)

    nums = counts(guild)
    changed: dict[str, int] = {}

    for key, cid in channel_ids().items():
        channel = guild.get_channel(cid)
        if channel is None:
            continue
        want = TEMPLATES[key].format(n=nums[key])
        if channel.name == want:
            continue
        try:
            await channel.edit(name=want, reason="Stats counter update")
            changed[key] = nums[key]
            print(f"stats: {key} -> {want}", flush=True)
        except discord.HTTPException as exc:
            # 429 здесь штатный: два переименования за 10 минут на канал.
            print(f"stats: {key} rename failed {exc.status}", flush=True)
        await asyncio.sleep(1)

    if changed:
        try:
            import json
            OUT.mkdir(parents=True, exist_ok=True)
            STATE.write_text(json.dumps({"counts": nums, "updated": changed},
                                        ensure_ascii=False), encoding="utf-8")
        except OSError:
            pass
    return nums


async def stats_loop(client: discord.Client, gid: int | None) -> None:
    """Долгоживущая задача: обновляет счётчики, пока бот онлайн."""
    await asyncio.sleep(5)
    while True:
        try:
            await update_once(client, gid)
        except Exception as exc:  # цикл не должен умирать
            print(f"stats loop error: {type(exc).__name__}: {exc}", flush=True)
        await asyncio.sleep(UPDATE_SECONDS)


def attach_stats_handlers(client: discord.Client, tree, gid: int | None) -> None:
    from discord import app_commands

    @tree.command(name="статы", description="Обновить счётчики участников и ботов")
    @app_commands.default_permissions(manage_guild=True)
    async def stats_cmd(interaction: discord.Interaction) -> None:
        await interaction.response.defer(ephemeral=True)
        nums = await update_once(client, interaction.guild_id or gid)
        if not nums:
            await interaction.followup.send("Не нашёл сервер.", ephemeral=True)
            return
        embed = discord.Embed(
            title="📊 Статистика сервера",
            description="Счётчики в названиях каналов обновлены.",
            colour=discord.Colour.blurple(),
        )
        embed.add_field(name="👥 Всего", value=f"**{nums['all']}**", inline=True)
        embed.add_field(name="🙋 Людей", value=f"**{nums['members']}**", inline=True)
        embed.add_field(name="🤖 Ботов", value=f"**{nums['bots']}**", inline=True)
        embed.set_footer(text=f"Автообновление раз в {UPDATE_SECONDS // 60} минут")
        await interaction.followup.send(embed=embed, ephemeral=True)

    # on_ready принадлежит games_bot, поэтому просто отдаём наружу функцию запуска
    client._stats_update_once = lambda: update_once(client, gid)  # type: ignore[attr-defined]
