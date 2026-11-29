"""Custom temporary voice channels ('Join to Create') + owner-only ephemeral controls."""
from __future__ import annotations

import json
import os
from pathlib import Path
import discord
from discord import app_commands

BASE_DIR = Path(__file__).resolve().parent
STATE_FILE = BASE_DIR / "report" / "temp_voice_channels.json"
DEFAULT_CATEGORY_ID = 1340630614746992700
DEFAULT_TRIGGER_NAME = "➕・ᴄᴏздᴀᴛь-ʙᴏйᴄ"
DEV_ROLE_ID = 1340630544953638963
SET_VOICE_STATUS_BIT = 1 << 48


def _load_temp_channels() -> dict[int, int]:
    if not STATE_FILE.exists():
        return {}
    try:
        raw = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        if isinstance(raw, list):
            return {int(cid): 0 for cid in raw}
        if isinstance(raw, dict):
            return {int(k): int(v) for k, v in raw.items()}
    except Exception:
        pass
    return {}


def _save_temp_channels(channels: dict[int, int]) -> None:
    try:
        STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        payload = {str(k): v for k, v in sorted(channels.items())}
        STATE_FILE.write_text(json.dumps(payload), encoding="utf-8")
    except Exception:
        pass


class RenameVoiceModal(discord.ui.Modal, title="Переименовать комнату"):
    name_input = discord.ui.TextInput(
        label="Новое название",
        placeholder="Например: 🎮 Катка в CS2",
        min_length=1,
        max_length=80,
    )

    def __init__(self, channel: discord.VoiceChannel):
        super().__init__()
        self.channel = channel

    async def on_submit(self, interaction: discord.Interaction) -> None:
        new_name = self.name_input.value.strip()
        try:
            await self.channel.edit(name=new_name, reason="Renamed by room owner")
            await interaction.response.send_message(
                f"✏️ Название изменено на **{new_name}**.", ephemeral=True
            )
        except discord.HTTPException as exc:
            await interaction.response.send_message(
                f"Не удалось переименовать: {exc.status}", ephemeral=True
            )


class LimitVoiceModal(discord.ui.Modal, title="Лимит участников"):
    limit_input = discord.ui.TextInput(
        label="Максимум человек (0 = без лимита)",
        placeholder="0–99",
        min_length=1,
        max_length=2,
    )

    def __init__(self, channel: discord.VoiceChannel):
        super().__init__()
        self.channel = channel

    async def on_submit(self, interaction: discord.Interaction) -> None:
        try:
            limit = int(self.limit_input.value.strip())
            if not 0 <= limit <= 99:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                "Введи целое число от `0` до `99`.", ephemeral=True
            )
            return
        try:
            await self.channel.edit(user_limit=limit, reason="Limit set by room owner")
            text = "без лимита" if limit == 0 else f"**{limit}** чел."
            await interaction.response.send_message(
                f"👥 Лимит комнаты установлен: {text}.", ephemeral=True
            )
        except discord.HTTPException as exc:
            await interaction.response.send_message(
                f"Не удалось изменить лимит: {exc.status}", ephemeral=True
            )


class KickSelect(discord.ui.Select):
    def __init__(self, channel: discord.VoiceChannel, owner_id: int):
        others = [m for m in channel.members if m.id != owner_id][:24]
        options = [
            discord.SelectOption(
                label="🔄 Обновить список",
                value="refresh",
                description="Показать актуальный список участников",
            )
        ]
        for m in others:
            options.append(
                discord.SelectOption(
                    label=m.display_name[:80],
                    value=str(m.id),
                    description="Нажми, чтобы выгнать из войса",
                )
            )
        super().__init__(
            placeholder="Выбери участника или обнови список...",
            options=options,
            row=0,
        )
        self.channel = channel
        self.owner_id = owner_id

    async def callback(self, interaction: discord.Interaction) -> None:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Управлять комнатой может только её создатель.", ephemeral=True
            )
            return
        val = self.values[0]
        if val == "refresh":
            await interaction.response.edit_message(
                content=(
                    f"🚫 **Выгнать участника** из {self.channel.mention}\n"
                    "-# Список обновлён. Выбери участника ниже:"
                ),
                view=KickMenuView(self.channel, self.owner_id),
            )
            return

        member = self.channel.guild.get_member(int(val))
        if member and member.voice and member.voice.channel == self.channel:
            try:
                await member.move_to(None, reason="Kicked by temp voice owner")
                await interaction.response.edit_message(
                    content=(
                        f"🚫 **Выгнать участника** из {self.channel.mention}\n"
                        f"✅ {member.display_name} отключён от комнаты.\n"
                        "-# Выбери следующего участника или нажми «🔄 Обновить список»:"
                    ),
                    view=KickMenuView(self.channel, self.owner_id),
                )
                return
            except discord.HTTPException as exc:
                await interaction.response.send_message(
                    f"Не удалось выгнать: {exc.status}", ephemeral=True
                )
                return

        await interaction.response.edit_message(
            content=(
                f"🚫 **Выгнать участника** из {self.channel.mention}\n"
                "Участник уже вышел. Список обновлён."
            ),
            view=KickMenuView(self.channel, self.owner_id),
        )


class KickMenuView(discord.ui.View):
    """Ephemeral kick dropdown with built-in 'Refresh' option and Back button."""

    def __init__(self, channel: discord.VoiceChannel, owner_id: int):
        super().__init__(timeout=900)
        self.channel = channel
        self.owner_id = owner_id
        self.add_item(KickSelect(channel, owner_id))

    @discord.ui.button(label="⬅️ Назад", style=discord.ButtonStyle.secondary, row=1)
    async def go_back(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Управлять комнатой может только её создатель.", ephemeral=True
            )
            return
        await interaction.response.edit_message(
            content=(
                f"⚙️ **Управление комнатой** {self.channel.mention}\n"
                "-# Это меню видишь только ты."
            ),
            view=VoiceControlView(self.channel, self.owner_id),
        )


class VoiceControlView(discord.ui.View):
    """Ephemeral control panel visible ONLY to the room creator."""

    def __init__(self, channel: discord.VoiceChannel, owner_id: int):
        super().__init__(timeout=900)
        self.channel = channel
        self.owner_id = owner_id

    async def on_error(
        self,
        interaction: discord.Interaction,
        error: Exception,
        item: discord.ui.Item,
    ) -> None:
        print(f"VoiceControlView error: {type(error).__name__}: {error}", flush=True)
        if not interaction.response.is_done():
            await interaction.response.send_message(
                f"Ошибка панели: `{type(error).__name__}: {error}`",
                ephemeral=True,
            )

    async def _check_owner(self, interaction: discord.Interaction) -> bool:
        if interaction.user.id != self.owner_id:
            await interaction.response.send_message(
                "Управлять комнатой может только её создатель.", ephemeral=True
            )
            return False
        return True

    @discord.ui.button(label="🔒 Закрыть / Открыть", style=discord.ButtonStyle.secondary, row=0)
    async def toggle_lock(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._check_owner(interaction):
            return
        everyone = self.channel.guild.default_role
        ow = self.channel.overwrites_for(everyone)
        currently_locked = ow.connect is False
        ow.connect = True if currently_locked else False
        try:
            await self.channel.set_permissions(everyone, overwrite=ow, reason="Toggled by owner")
            msg = "🔓 Комната **открыта** для всех." if currently_locked else "🔒 Комната **закрыта** от новых входов."
            await interaction.response.send_message(msg, ephemeral=True)
        except discord.HTTPException as exc:
            await interaction.response.send_message(f"Ошибка: {exc.status}", ephemeral=True)

    @discord.ui.button(label="✏️ Название", style=discord.ButtonStyle.primary, row=0)
    async def rename(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._check_owner(interaction):
            return
        await interaction.response.send_modal(RenameVoiceModal(self.channel))

    @discord.ui.button(label="👥 Лимит", style=discord.ButtonStyle.primary, row=0)
    async def set_limit(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._check_owner(interaction):
            return
        await interaction.response.send_modal(LimitVoiceModal(self.channel))

    @discord.ui.button(label="🚫 Выгнать", style=discord.ButtonStyle.danger, row=0)
    async def open_kick_menu(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._check_owner(interaction):
            return
        await interaction.response.edit_message(
            content=(
                f"🚫 **Выгнать участника** из {self.channel.mention}\n"
                "-# Выбери участника в списке ниже (или нажми «🔄 Обновить список»):"
            ),
            view=KickMenuView(self.channel, self.owner_id),
        )


class VoiceLauncherView(discord.ui.View):
    """Persistent button inside a temp voice channel; opens an ephemeral owner-only panel."""

    def __init__(self, temp_channels: dict[int, int]):
        super().__init__(timeout=None)
        self.temp_channels = temp_channels

    async def on_error(
        self,
        interaction: discord.Interaction,
        error: Exception,
        item: discord.ui.Item,
    ) -> None:
        print(f"VoiceLauncherView error: {type(error).__name__}: {error}", flush=True)
        if not interaction.response.is_done():
            await interaction.response.send_message(
                f"Ошибка кнопки: `{type(error).__name__}: {error}`",
                ephemeral=True,
            )

    @discord.ui.button(
        label="Управление комнатой",
        emoji="⚙️",
        style=discord.ButtonStyle.secondary,
        custom_id="voice:owner_panel",
    )
    async def open_panel(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        try:
            ch = interaction.channel
            if not isinstance(ch, discord.VoiceChannel) or ch.id not in self.temp_channels:
                await interaction.response.send_message(
                    "Эта кнопка работает только внутри временного голосового канала.",
                    ephemeral=True,
                )
                return
            owner_id = self.temp_channels.get(ch.id, 0)
            if owner_id != interaction.user.id:
                await interaction.response.send_message(
                    "Управлять комнатой может только её создатель.", ephemeral=True
                )
                return
            await interaction.response.send_message(
                f"⚙️ **Управление комнатой** {ch.mention}\n"
                "-# Это меню видишь только ты.",
                view=VoiceControlView(ch, owner_id),
                ephemeral=True,
            )
        except Exception as exc:
            print(f"open_panel exception: {type(exc).__name__}: {exc}", flush=True)
            if not interaction.response.is_done():
                await interaction.response.send_message(
                    f"Ошибка: `{type(exc).__name__}: {exc}`", ephemeral=True
                )


def attach_voice_handlers(
    client: discord.Client,
    tree: app_commands.CommandTree,
    guild_id: int | None,
) -> None:
    """Attach Join-to-Create voice channel handlers and /войс command."""
    category_id = int(os.environ.get("CATEGORY_ID", DEFAULT_CATEGORY_ID))
    trigger_name = os.environ.get("TRIGGER_CHANNEL_NAME", DEFAULT_TRIGGER_NAME)
    env_trigger = os.environ.get("TRIGGER_CHANNEL_ID", "").strip()
    temp_channels = _load_temp_channels()
    state: dict[str, object] = {
        "trigger_id": int(env_trigger) if env_trigger.isdigit() else None,
        "temp_channels": temp_channels,
    }
    launcher_view: VoiceLauncherView | None = None

    async def ensure_trigger_channel() -> None:
        nonlocal launcher_view
        if launcher_view is None:
            launcher_view = VoiceLauncherView(temp_channels)
            client.add_view(launcher_view)
        gid = guild_id or (client.guilds[0].id if client.guilds else None)
        if not gid:
            return
        guild = client.get_guild(gid)
        if not guild:
            return

        tid = state["trigger_id"]
        if isinstance(tid, int):
            existing = guild.get_channel(tid)
            if isinstance(existing, discord.VoiceChannel):
                return

        for ch in guild.voice_channels:
            if ch.name == trigger_name:
                state["trigger_id"] = ch.id
                return

        category = guild.get_channel(category_id)
        created = await guild.create_voice_channel(
            name=trigger_name,
            category=category if isinstance(category, discord.CategoryChannel) else None,
            reason="Auto-created Join-to-Create voice channel",
        )
        state["trigger_id"] = created.id
        print(f"Created trigger voice channel: {created.name} ({created.id})", flush=True)

    client._ensure_voice_trigger = ensure_trigger_channel  # type: ignore[attr-defined]

    @tree.command(name="войс", description="Панель управления твоей голосовой комнатой")
    async def voice_cmd(interaction: discord.Interaction) -> None:
        member = interaction.guild.get_member(interaction.user.id) if interaction.guild else None
        vc = member.voice.channel if (member and member.voice) else None
        if not isinstance(vc, discord.VoiceChannel) or vc.id not in temp_channels:
            await interaction.response.send_message(
                f"Зайди в <#{state['trigger_id']}>, чтобы создать свою голосовую комнату.",
                ephemeral=True,
            )
            return
        owner_id = temp_channels.get(vc.id, 0)
        if owner_id != interaction.user.id:
            await interaction.response.send_message(
                "Управлять комнатой может только её создатель.", ephemeral=True
            )
            return
        await interaction.response.send_message(
            f"⚙️ **Управление комнатой** {vc.mention}\n-# Это меню видишь только ты.",
            view=VoiceControlView(vc, owner_id),
            ephemeral=True,
        )

    @client.event
    async def on_guild_channel_delete(channel: discord.abc.GuildChannel) -> None:
        if channel.id in temp_channels:
            temp_channels.pop(channel.id, None)
            _save_temp_channels(temp_channels)

    @client.event
    async def on_voice_state_update(
        member: discord.Member,
        before: discord.VoiceState,
        after: discord.VoiceState,
    ) -> None:
        if guild_id and member.guild.id != guild_id:
            return

        old_ch = before.channel
        new_ch = after.channel
        if old_ch == new_ch:
            return

        if old_ch and old_ch.id in temp_channels and len(old_ch.members) == 0:
            temp_channels.pop(old_ch.id, None)
            _save_temp_channels(temp_channels)
            try:
                await old_ch.delete(reason="Empty temporary voice channel")
            except discord.HTTPException as exc:
                print(f"Failed to delete temp voice {old_ch.id}: {exc}", flush=True)

        trigger_id = state["trigger_id"]
        if new_ch and isinstance(trigger_id, int) and new_ch.id == trigger_id:
            category = member.guild.get_channel(category_id) or new_ch.category
            channel_name = f"🔊・{member.display_name}"[:95]
            overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
                member.guild.default_role: discord.PermissionOverwrite.from_pair(
                    discord.Permissions.none(),
                    discord.Permissions(SET_VOICE_STATUS_BIT),
                ),
                member.guild.me: discord.PermissionOverwrite.from_pair(
                    discord.Permissions(SET_VOICE_STATUS_BIT),
                    discord.Permissions.none(),
                ),
                member: discord.PermissionOverwrite(
                    manage_channels=True,
                    connect=True,
                    move_members=True,
                ),
            }
            dev_role = member.guild.get_role(DEV_ROLE_ID)
            if dev_role:
                overwrites[dev_role] = discord.PermissionOverwrite.from_pair(
                    discord.Permissions(SET_VOICE_STATUS_BIT),
                    discord.Permissions.none(),
                )
            try:
                created = await member.guild.create_voice_channel(
                    name=channel_name,
                    category=category if isinstance(category, discord.CategoryChannel) else None,
                    overwrites=overwrites,
                    reason=f"Custom voice for {member}",
                )
                temp_channels[created.id] = member.id
                _save_temp_channels(temp_channels)
                try:
                    route = discord.http.Route("PUT", "/channels/{channel_id}/voice-status", channel_id=created.id)
                    await client.http.request(route, json={"status": f"👑 Комната {member.display_name}"[:500]})
                except Exception:
                    pass
                await member.move_to(created, reason="Moved to custom voice channel")
                try:
                    await created.send(
                        f"👑 Комната для {member.mention} создана. Настрой её через кнопку ниже или `/войс`:",
                        view=launcher_view or VoiceLauncherView(temp_channels),
                    )
                except discord.HTTPException:
                    pass
            except discord.HTTPException as exc:
                print(f"Failed to create/move voice for {member}: {exc}", flush=True)
