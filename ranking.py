"""Рейтинг участников: XP за сообщения, уровни, роли за уровни.

Аналог «Рейтинга участников» у JuniperBot. Контент сообщений не читается,
поэтому привилегированный Message Content intent не нужен.

Роли за уровни задаются переменной окружения LEVEL_ROLES в формате "5:id,10:id".
"""
from __future__ import annotations

import json
import math
import os
import random
import time

import discord
from discord import app_commands

from common import OUT

LEVELS = OUT / "levels.json"

XP_MIN, XP_MAX = 15, 25
COOLDOWN_SECONDS = 60


# ------------------------------------------------------------------ storage
def _load() -> dict:
    if not LEVELS.exists():
        return {}
    try:
        return json.loads(LEVELS.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}


def _save(data: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    LEVELS.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


# ------------------------------------------------------------------ maths
def xp_for_level(level: int) -> int:
    """Сколько XP нужно накопить, чтобы достичь уровня (всего)."""
    return 50 * level * (level + 1)


def level_from_xp(xp: int) -> int:
    if xp <= 0:
        return 0
    return max(0, int((-50 + math.sqrt(2500 + 200 * xp)) / 100))


def progress(xp: int) -> tuple[int, int, int, float]:
    """(уровень, xp внутри уровня, сколько нужно до следующего, доля 0..1)."""
    level = level_from_xp(xp)
    base = xp_for_level(level)
    need = xp_for_level(level + 1) - base
    have = max(0, xp - base)
    return level, have, need, (have / need if need else 0.0)


def level_roles() -> dict[int, int]:
    raw = os.environ.get("LEVEL_ROLES", "").strip()
    result: dict[int, int] = {}
    for chunk in raw.split(","):
        if ":" not in chunk:
            continue
        level, _, role = chunk.partition(":")
        if level.strip().isdigit() and role.strip().isdigit():
            result[int(level)] = int(role)
    return result


# ------------------------------------------------------------------ core
def grant_xp(user_id: int, name: str, amount: int) -> tuple[int, int, int]:
    """Начисляет XP. Возвращает (старый уровень, новый уровень, всего XP)."""
    data = _load()
    record = data.setdefault(str(user_id), {"xp": 0, "name": name})
    record["name"] = name
    before = level_from_xp(record["xp"])
    record["xp"] += amount
    after = level_from_xp(record["xp"])
    _save(data)
    return before, after, record["xp"]


def top_users(limit: int = 10) -> list[tuple[str, dict]]:
    data = _load()
    ranked = sorted(data.items(), key=lambda kv: kv[1].get("xp", 0), reverse=True)
    return ranked[:limit]


def rank_of(user_id: int) -> int | None:
    data = _load()
    order = sorted(data.items(), key=lambda kv: kv[1].get("xp", 0), reverse=True)
    for i, (uid, _) in enumerate(order, start=1):
        if uid == str(user_id):
            return i
    return None


def level_embed(member: discord.abc.User, xp: int, rank: int | None) -> discord.Embed:
    level, have, need, share = progress(xp)
    filled = int(share * 20)
    bar = "█" * filled + "░" * (20 - filled)
    embed = discord.Embed(title=f"🏆 {getattr(member, 'display_name', member.name)}",
                          colour=discord.Colour.gold())
    embed.add_field(name="Уровень", value=f"**{level}**", inline=True)
    embed.add_field(name="XP", value=f"**{xp}**", inline=True)
    embed.add_field(name="Место", value=f"**#{rank}**" if rank else "—", inline=True)
    embed.add_field(name=f"До уровня {level + 1}",
                    value=f"`{bar}` {have}/{need}", inline=False)
    return embed


# ------------------------------------------------------------------ setup
def attach_ranking_handlers(client: discord.Client, tree, gid: int | None) -> None:

    @tree.command(name="уровень", description="Показать уровень и опыт")
    @app_commands.describe(member="Чей уровень смотреть (по умолчанию — свой)")
    async def level_cmd(interaction: discord.Interaction,
                        member: discord.Member | None = None) -> None:
        target = member or interaction.user
        record = _load().get(str(target.id), {})
        await interaction.response.send_message(
            embed=level_embed(target, record.get("xp", 0), rank_of(target.id)))

    @tree.command(name="топ", description="Топ участников по опыту")
    async def top_cmd(interaction: discord.Interaction) -> None:
        rows = top_users(10)
        if not rows:
            await interaction.response.send_message(
                "Пока никто не общался — опыт начисляется за сообщения.",
                ephemeral=True)
            return
        embed = discord.Embed(title="🏆 Топ по опыту", colour=discord.Colour.gold())
        medals = ["🥇", "🥈", "🥉"]
        lines = []
        for i, (uid, rec) in enumerate(rows):
            badge = medals[i] if i < len(medals) else f"{i + 1}."
            level = level_from_xp(rec.get("xp", 0))
            lines.append(f"{badge} **{rec.get('name', uid)}** — "
                         f"{rec.get('xp', 0)} XP · ур. {level}")
        embed.description = "\n".join(lines)
        await interaction.response.send_message(embed=embed)

    @client.event
    async def on_message(message: discord.Message) -> None:
        if message.author.bot or message.guild is None:
            return
        if gid and message.guild.id != gid:
            return

        data = _load()
        record = data.get(str(message.author.id), {})
        now = time.time()
        if now - float(record.get("last", 0)) < COOLDOWN_SECONDS:
            return

        record["last"] = now
        data[str(message.author.id)] = record
        _save(data)

        before, after, total = grant_xp(message.author.id,
                                        message.author.display_name,
                                        random.randint(XP_MIN, XP_MAX))
        if after <= before:
            return

        # роль за достигнутый уровень
        roles = level_roles()
        role_id = max((lvl for lvl in roles if lvl <= after), default=None)
        if role_id is not None:
            role = message.guild.get_role(roles[role_id])
            if role and role not in message.author.roles:
                try:
                    await message.author.add_roles(role, reason=f"Level {after}")
                except discord.HTTPException:
                    pass

        try:
            await message.channel.send(
                f"🎉 {message.author.mention} достиг **{after}** уровня!",
                allowed_mentions=discord.AllowedMentions.none(),
                delete_after=30)
        except discord.HTTPException:
            pass
