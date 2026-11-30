"""Модерация: предупреждения, тайм-ауты, кик, бан, очистка чата.

Аналог раздела «Модерирование» у JuniperBot, но без веб-панели:
всё через слэш-команды, предупреждения хранятся в report/warns.json.
"""
from __future__ import annotations

import datetime as dt
import json

import discord
from discord import app_commands

from common import OUT

WARNS = OUT / "warns.json"


# ------------------------------------------------------------------ storage
def _load() -> dict:
    if not WARNS.exists():
        return {}
    try:
        return json.loads(WARNS.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return {}


def _save(data: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    WARNS.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def add_warn(user_id: int, moderator: str, reason: str) -> dict:
    data = _load()
    items = data.setdefault(str(user_id), [])
    warn = {
        "id": (max((w.get("id", 0) for w in items), default=0) + 1),
        "reason": reason or "без причины",
        "moderator": moderator,
        "at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"),
    }
    items.append(warn)
    _save(data)
    return warn


def list_warns(user_id: int) -> list[dict]:
    return _load().get(str(user_id), [])


def remove_warn(user_id: int, warn_id: int | None = None) -> int:
    """Удаляет одно предупреждение или все (warn_id=None). Возвращает сколько снято."""
    data = _load()
    key = str(user_id)
    items = data.get(key, [])
    if warn_id is None:
        removed = len(items)
        data.pop(key, None)
    else:
        kept = [w for w in items if w.get("id") != warn_id]
        removed = len(items) - len(kept)
        if kept:
            data[key] = kept
        else:
            data.pop(key, None)
    if removed:
        _save(data)
    return removed


# ------------------------------------------------------------------ guards
def _guard(interaction: discord.Interaction, target: discord.Member,
           permission: str) -> str | None:
    """Возвращает текст ошибки или None, если действие разрешено."""
    me = interaction.guild.me if interaction.guild else None
    author = interaction.user

    if not isinstance(author, discord.Member):
        return "Команда работает только на сервере."
    if not getattr(author.guild_permissions, permission, False):
        return "У тебя нет прав на это действие."
    if target.id == author.id:
        return "Нельзя применить это к себе."
    if target.id == interaction.guild.owner_id:
        return "Нельзя применить это к владельцу сервера."
    if target.id == me.id:
        return "Нельзя применить это к боту."
    if me and target.top_role >= me.top_role:
        return "Моя роль ниже роли участника — Discord не даст это сделать."
    if author.id != interaction.guild.owner_id and target.top_role >= author.top_role:
        return "Роль участника выше или равна твоей."
    return None


async def _deny(interaction: discord.Interaction, text: str) -> None:
    if interaction.response.is_done():
        await interaction.followup.send(text, ephemeral=True)
    else:
        await interaction.response.send_message(text, ephemeral=True)


# ------------------------------------------------------------------ setup
def attach_moderation_handlers(client: discord.Client, tree, gid: int | None) -> None:

    @tree.command(name="пред", description="Выдать предупреждение участнику")
    @app_commands.describe(member="Кого предупредить", reason="За что")
    @app_commands.default_permissions(moderate_members=True)
    async def warn_cmd(interaction: discord.Interaction, member: discord.Member,
                       reason: str = "без причины") -> None:
        error = _guard(interaction, member, "moderate_members")
        if error:
            await _deny(interaction, error)
            return
        warn = add_warn(member.id, interaction.user.display_name, reason)
        total = len(list_warns(member.id))
        await interaction.response.send_message(
            f"✅ **{member.display_name}** предупреждён · `#{warn['id']}`\n"
            f"▸ Причина: {warn['reason']}\n▸ Всего предупреждений: **{total}**",
            allowed_mentions=discord.AllowedMentions.none(),
        )
        try:
            await member.send(f"⚠️ Ты получил предупреждение на сервере "
                              f"**{interaction.guild.name}**.\nПричина: {warn['reason']}")
        except discord.HTTPException:
            pass

    @tree.command(name="преды", description="Показать предупреждения участника")
    @app_commands.describe(member="Чьи предупреждения смотреть")
    @app_commands.default_permissions(moderate_members=True)
    async def warns_cmd(interaction: discord.Interaction, member: discord.Member) -> None:
        items = list_warns(member.id)
        if not items:
            await interaction.response.send_message(
                f"У **{member.display_name}** нет предупреждений.", ephemeral=True)
            return
        embed = discord.Embed(title=f"Предупреждения · {member.display_name}",
                              colour=discord.Colour.orange())
        for w in items[-10:]:
            embed.add_field(name=f"#{w['id']} · {w['at']}",
                            value=f"{w['reason']}\n-# выдал {w['moderator']}",
                            inline=False)
        embed.set_footer(text=f"Всего: {len(items)}")
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @tree.command(name="снятьпред", description="Снять одно предупреждение или все")
    @app_commands.describe(member="С кого снять", warn_id="Номер предупреждения; пусто — снять все")
    @app_commands.default_permissions(moderate_members=True)
    async def unwarn_cmd(interaction: discord.Interaction, member: discord.Member,
                         warn_id: int | None = None) -> None:
        removed = remove_warn(member.id, warn_id)
        if not removed:
            await interaction.response.send_message(
                "Такого предупреждения нет.", ephemeral=True)
            return
        what = "все предупреждения" if warn_id is None else f"предупреждение #{warn_id}"
        await interaction.response.send_message(
            f"🧹 С **{member.display_name}** снято {what} (шт.: {removed}).",
            ephemeral=True)

    @tree.command(name="мут", description="Выдать тайм-аут участнику")
    @app_commands.describe(member="Кого замутить", minutes="На сколько минут", reason="За что")
    @app_commands.default_permissions(moderate_members=True)
    async def mute_cmd(interaction: discord.Interaction, member: discord.Member,
                       minutes: int = 10, reason: str = "без причины") -> None:
        error = _guard(interaction, member, "moderate_members")
        if error:
            await _deny(interaction, error)
            return
        minutes = max(1, min(minutes, 40320))  # предел Discord — 28 дней
        until = discord.utils.utcnow() + dt.timedelta(minutes=minutes)
        try:
            await member.timeout(until, reason=f"{interaction.user}: {reason}")
        except discord.HTTPException as exc:
            await _deny(interaction, f"Discord отклонил тайм-аут: {exc.status}")
            return
        await interaction.response.send_message(
            f"🔇 **{member.display_name}** в тайм-ауте на **{minutes} мин.**\n"
            f"▸ Причина: {reason}",
            allowed_mentions=discord.AllowedMentions.none())

    @tree.command(name="кик", description="Кикнуть участника")
    @app_commands.describe(member="Кого кикнуть", reason="За что")
    @app_commands.default_permissions(kick_members=True)
    async def kick_cmd(interaction: discord.Interaction, member: discord.Member,
                       reason: str = "без причины") -> None:
        error = _guard(interaction, member, "kick_members")
        if error:
            await _deny(interaction, error)
            return
        try:
            await member.kick(reason=f"{interaction.user}: {reason}")
        except discord.HTTPException as exc:
            await _deny(interaction, f"Discord отклонил кик: {exc.status}")
            return
        await interaction.response.send_message(
            f"👢 **{member.display_name}** кикнут.\n▸ Причина: {reason}")

    @tree.command(name="бан", description="Забанить участника")
    @app_commands.describe(member="Кого забанить", reason="За что",
                           delete_days="Удалить сообщения за N дней (0–7)")
    @app_commands.default_permissions(ban_members=True)
    async def ban_cmd(interaction: discord.Interaction, member: discord.Member,
                      reason: str = "без причины", delete_days: int = 0) -> None:
        error = _guard(interaction, member, "ban_members")
        if error:
            await _deny(interaction, error)
            return
        delete_days = max(0, min(delete_days, 7))
        try:
            await member.ban(reason=f"{interaction.user}: {reason}",
                             delete_message_days=delete_days)
        except discord.HTTPException as exc:
            await _deny(interaction, f"Discord отклонил бан: {exc.status}")
            return
        await interaction.response.send_message(
            f"⛔ **{member.display_name}** забанен.\n▸ Причина: {reason}")

    @tree.command(name="разбан", description="Разбанить пользователя по ID")
    @app_commands.describe(user="Пользователь или его ID",
                           reason="Причина снятия бана")
    @app_commands.default_permissions(ban_members=True)
    async def unban_cmd(interaction: discord.Interaction, user: discord.User,
                        reason: str = "без причины") -> None:
        if not isinstance(interaction.user, discord.Member) or \
                not interaction.user.guild_permissions.ban_members:
            await _deny(interaction, "Нужно право «Банить участников».")
            return
        try:
            await interaction.guild.unban(user, reason=f"{interaction.user}: {reason}")
        except discord.NotFound:
            await _deny(interaction, "Этот пользователь не в бане — проверить ID.")
            return
        except discord.HTTPException as exc:
            await _deny(interaction, f"Discord отклонил разбан: {exc.status}")
            return
        await interaction.response.send_message(
            f"✅ **{user}** разбанен.\n▸ Причина: {reason}",
            allowed_mentions=discord.AllowedMentions.none())
        try:
            await user.send(f"Твой бан на сервере **{interaction.guild.name}** снят.\n"
                            f"Причина: {reason}")
        except discord.HTTPException:
            pass

    @tree.command(name="размут", description="Снять тайм-аут с участника")
    @app_commands.describe(member="С кого снять тайм-аут", reason="Причина")
    @app_commands.default_permissions(moderate_members=True)
    async def unmute_cmd(interaction: discord.Interaction, member: discord.Member,
                         reason: str = "без причины") -> None:
        error = _guard(interaction, member, "moderate_members")
        if error:
            await _deny(interaction, error)
            return
        if not member.is_timed_out():
            await _deny(interaction, f"У **{member.display_name}** нет тайм-аута.")
            return
        try:
            await member.timeout(None, reason=f"{interaction.user}: {reason}")
        except discord.HTTPException as exc:
            await _deny(interaction, f"Discord отклонил снятие тайм-аута: {exc.status}")
            return
        await interaction.response.send_message(
            f"🔊 С **{member.display_name}** снят тайм-аут.\n▸ Причина: {reason}",
            allowed_mentions=discord.AllowedMentions.none())

    @tree.command(name="очистить", description="Удалить последние сообщения в канале")
    @app_commands.describe(count="Сколько сообщений удалить (1–200)",
                           member="Только сообщения этого участника")
    @app_commands.default_permissions(manage_messages=True)
    async def purge_cmd(interaction: discord.Interaction, count: int = 20,
                        member: discord.Member | None = None) -> None:
        if not isinstance(interaction.user, discord.Member) or \
                not interaction.user.guild_permissions.manage_messages:
            await _deny(interaction, "Нужно право «Управлять сообщениями».")
            return
        count = max(1, min(count, 200))
        await interaction.response.defer(ephemeral=True)
        check = (lambda m: m.author.id == member.id) if member else (lambda m: True)
        deleted = await interaction.channel.purge(limit=count, check=check,
                                                  reason=f"{interaction.user}: purge")
        target = f" от **{member.display_name}**" if member else ""
        await interaction.followup.send(
            f"🧹 Удалено сообщений{target}: **{len(deleted)}**.", ephemeral=True)
