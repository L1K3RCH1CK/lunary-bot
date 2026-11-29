"""Staff recruitment system: public Helper applications + Helper-only Moderator promotion."""
from __future__ import annotations

import asyncio
import datetime as dt
import json
from pathlib import Path
import discord

BASE_DIR = Path(__file__).resolve().parent
HELPER_SINCE_FILE = BASE_DIR / "report" / "helper_since.json"

CHAT_CATEGORY_ID = 1340630610233786369      # 💬 ▸ ʟᴜɴᴀʀʏ // чᴀᴛ
LOGS_CATEGORY_ID = 1340630620144926722      # 🛡️ ▸ ʟᴜɴᴀʀʏ // ᴧᴏᴦи
STAFF_CATEGORY_ID = 1576389735641784474     # 🛡️ ▸ ʟᴜɴᴀʀʏ // ᴄᴛᴀɸɸ
INTERVIEW_VC_ID = 1576389740951773429       # 🎙️・ᴄᴏбᴇᴄᴇдᴏʙᴀниᴇ
MODLOG_CHANNEL_ID = 1576342760439545956     # 🛡️・ʍод-ᴧᴏᴦ
APPLY_CHANNEL_NAME = "📝・нᴀбᴏᴩ-ʙ-ᴄᴛᴀɸɸ"
PROMOTE_CHANNEL_NAME = "⚔️・ᴨᴏʙыɯᴇниᴇ-ʍᴏд"
REVIEW_CHANNEL_NAME = "📋・зᴀяʙᴋи-ʙ-ᴄᴛᴀɸɸ"

DEV_ROLE_ID = 1340630544953638963
HELPER_ROLE_ID = 1340630529883504660
SR_HELPER_ROLE_ID = 1340630531490058311
MODERATOR_ROLE_ID = 1340630534165889026
STAFF_BASE_ROLE_ID = 1340630526842765436
TICKET_REVIEW_ROLE_IDS = (
    1340630544953638963,  # Developer
    1340630544005988423,  # Тех. админ
    1340630542986514494,  # Гл. админ
    1340630541501857802,  # Сеньор дискорда
    1340630539073228831,  # Администратор
    1340630538016395296,  # Мл. админ
    1340630536842117172,  # Куратор
    1340630535839547412,  # Ст. модератор
    1340630534165889026,  # Модератор
)


def _load_helper_since() -> dict[str, str]:
    if not HELPER_SINCE_FILE.exists():
        return {}
    try:
        return json.loads(HELPER_SINCE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_helper_since(data: dict[str, str]) -> None:
    try:
        HELPER_SINCE_FILE.parent.mkdir(parents=True, exist_ok=True)
        HELPER_SINCE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")
    except Exception:
        pass


def _extract_app_info(message: discord.Message | None) -> tuple[int | None, str]:
    if not message or not message.embeds:
        return None, "helper"
    emb = message.embeds[0]
    role_key = "moderator" if "Модератор" in (emb.title or "") else "helper"
    user_id = None
    for f in emb.fields:
        if f.name == "Кандидат" and f.value and f.value.startswith("<@") and f.value.endswith(">"):
            digits = f.value.strip("<@!>")
            if digits.isdigit():
                user_id = int(digits)
                break
    return user_id, role_key


class StaffReviewView(discord.ui.View):
    """Approve / Reject buttons in the private staff-review channel."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    async def _is_reviewer(self, interaction: discord.Interaction) -> bool:
        member = interaction.guild.get_member(interaction.user.id) if interaction.guild else None
        ok = bool(
            member
            and (
                member.guild_permissions.administrator
                or any(r.id == DEV_ROLE_ID for r in member.roles)
            )
        )
        if not ok:
            await interaction.response.send_message(
                "Рассматривать заявки может только разработчик или администратор.",
                ephemeral=True,
            )
        return ok

    @discord.ui.button(
        label="Принять",
        emoji="✅",
        style=discord.ButtonStyle.success,
        custom_id="staff:accept",
    )
    async def accept(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._is_reviewer(interaction):
            return
        user_id, role_key = _extract_app_info(interaction.message)
        guild = interaction.guild
        candidate = guild.get_member(user_id) if (guild and user_id) else None

        role_id = MODERATOR_ROLE_ID if role_key == "moderator" else HELPER_ROLE_ID
        role_title = "Модератор" if role_key == "moderator" else "Хелпер"
        granted = False
        if candidate and guild:
            roles_to_add = [
                r for r in (guild.get_role(role_id), guild.get_role(STAFF_BASE_ROLE_ID)) if r
            ]
            if roles_to_add:
                try:
                    await candidate.add_roles(*roles_to_add, reason=f"Staff application accepted by {interaction.user}")
                    granted = True
                    if role_key == "helper":
                        since = _load_helper_since()
                        since[str(candidate.id)] = dt.datetime.now(dt.timezone.utc).isoformat()
                        _save_helper_since(since)
                except discord.HTTPException:
                    pass

        for c in self.children:
            c.disabled = True
        if interaction.message and interaction.message.embeds:
            emb = interaction.message.embeds[0].copy()
            emb.colour = discord.Colour.green()
            emb.add_field(
                name="Решение",
                value=f"✅ Принят(а) на **{role_title}** ({interaction.user.mention})",
                inline=False,
            )
            await interaction.response.edit_message(embed=emb, view=self)
        else:
            await interaction.response.send_message(f"✅ Заявка принята ({role_title}).", ephemeral=True)

        if candidate:
            try:
                note = f"Роль **{role_title}** уже выдана на сервере!" if granted else "Администрация скоро выдаст роль."
                await candidate.send(
                    f"🎉 Поздравляем! Твоя заявка на должность **{role_title}** на сервере **{guild.name}** одобрена! {note}"
                )
            except discord.HTTPException:
                pass

    @discord.ui.button(
        label="Отклонить",
        emoji="❌",
        style=discord.ButtonStyle.danger,
        custom_id="staff:reject",
    )
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._is_reviewer(interaction):
            return
        user_id, role_key = _extract_app_info(interaction.message)
        guild = interaction.guild
        candidate = guild.get_member(user_id) if (guild and user_id) else None
        role_title = "Модератор" if role_key == "moderator" else "Хелпер"

        for c in self.children:
            c.disabled = True
        if interaction.message and interaction.message.embeds:
            emb = interaction.message.embeds[0].copy()
            emb.colour = discord.Colour.red()
            emb.add_field(
                name="Решение",
                value=f"❌ Отклонено ({interaction.user.mention})",
                inline=False,
            )
            await interaction.response.edit_message(embed=emb, view=self)
        else:
            await interaction.response.send_message("❌ Заявка отклонена.", ephemeral=True)

        if candidate and guild:
            try:
                await candidate.send(
                    f"К сожалению, твоя заявка на должность **{role_title}** на сервере **{guild.name}** сейчас отклонена."
                )
            except discord.HTTPException:
                pass

    @discord.ui.button(
        label="Закрыть тикет",
        emoji="🔒",
        style=discord.ButtonStyle.secondary,
        custom_id="staff:close",
    )
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        if not await self._is_reviewer(interaction):
            return
        ch = interaction.channel
        if not isinstance(ch, discord.TextChannel) or not (
            ch.name.startswith("🛡️-") or ch.name.startswith("⚔️-")
        ):
            await interaction.response.send_message(
                "Эта кнопка работает только внутри тикета заявки.", ephemeral=True
            )
            return
        await interaction.response.send_message("🔒 Тикет заявки закрывается...", ephemeral=True)
        await asyncio.sleep(1.5)
        try:
            await ch.delete(reason=f"Staff application ticket closed by {interaction.user}")
        except discord.HTTPException:
            pass


class StaffApplyModal(discord.ui.Modal):
    age_tz = discord.ui.TextInput(
        label="Возраст и часовой пояс",
        placeholder="Например: 17 лет, МСК (UTC+3)",
        min_length=2,
        max_length=60,
    )
    online = discord.ui.TextInput(
        label="Сколько времени в день готов уделять?",
        placeholder="Например: 2–4 часа в день",
        min_length=2,
        max_length=60,
    )
    experience = discord.ui.TextInput(
        label="Опыт модерации (если есть)",
        style=discord.TextStyle.paragraph,
        placeholder="Где был(а) хелпером/модератором, какие задачи выполнял(а)",
        required=False,
        max_length=400,
    )
    about = discord.ui.TextInput(
        label="Почему хочешь в стафф?",
        style=discord.TextStyle.paragraph,
        placeholder="Коротко о себе и почему выбираешь эту должность",
        min_length=5,
        max_length=600,
    )

    def __init__(self, role_key: str, get_review_channel, review_view: StaffReviewView):
        title = "🛡️ Заявка на Хелпера" if role_key == "helper" else "⚔️ Заявка на Модератора"
        super().__init__(title=title)
        self.role_key = role_key
        self._get_review_channel = get_review_channel
        self.review_view = review_view

    async def on_submit(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if not guild:
            return
        role_title = "Хелпер" if self.role_key == "helper" else "Модератор"
        embed = discord.Embed(
            title=f"📋 Заявка на должность: {role_title}",
            colour=discord.Colour.blurple(),
        )
        embed.set_author(
            name=interaction.user.display_name,
            icon_url=interaction.user.display_avatar.url,
        )
        embed.add_field(name="Кандидат", value=interaction.user.mention, inline=True)
        embed.add_field(name="Должность", value=role_title, inline=True)
        embed.add_field(name="Возраст / пояс", value=self.age_tz.value.strip(), inline=True)
        embed.add_field(name="Онлайн", value=self.online.value.strip(), inline=True)
        exp_text = self.experience.value.strip() if self.experience.value else "Без опыта"
        embed.add_field(name="Опыт", value=exp_text or "Без опыта", inline=False)
        embed.add_field(name="О себе", value=self.about.value.strip(), inline=False)
        if self.role_key == "moderator":
            since = _load_helper_since()
            raw_dt = since.get(str(interaction.user.id))
            if raw_dt:
                days = (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(raw_dt)).days
                tenure = f"{days} дн. (рекомендовано 14–21 дн., либо раньше по решению администрации)"
            else:
                tenure = "Назначен(а) вручную (проверьте стаж: 2–3 недели или решение администрации)"
            embed.add_field(name="Стаж на Хелпере", value=tenure, inline=False)
        embed.set_footer(text="Собеседование проводится в канале 🎙️・ᴄᴏбᴇᴄᴇдᴏʙᴀниᴇ")

        prefix = "🛡️-заявка" if self.role_key == "helper" else "⚔️-повышение"
        safe_nick = "".join(c for c in interaction.user.name.lower() if c.isalnum() or c in "-_")[:18] or str(interaction.user.id)[-4:]
        overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            interaction.user: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True
            ),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, manage_channels=True, embed_links=True
            ),
        }
        for rid in TICKET_REVIEW_ROLE_IDS:
            role = guild.get_role(rid)
            if role:
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True, send_messages=True, read_message_history=True
                )

        staff_cat = guild.get_channel(STAFF_CATEGORY_ID) or guild.get_channel(LOGS_CATEGORY_ID)
        ticket_ch = await guild.create_text_channel(
            f"{prefix}-{safe_nick}",
            category=staff_cat if isinstance(staff_cat, discord.CategoryChannel) else None,
            overwrites=overwrites,
            reason=f"Staff application ticket by {interaction.user}",
        )
        await ticket_ch.send(
            content=(
                f"{interaction.user.mention}, **ожидайте собеседование** в канале <#{INTERVIEW_VC_ID}>! "
                "Администрация рассмотрит вашу заявку и свяжется с вами здесь."
            ),
            embed=embed,
            view=self.review_view,
        )

        review_ch = await self._get_review_channel(guild)
        if review_ch:
            try:
                await review_ch.send(
                    f"📩 Новая заявка на **{role_title}** от {interaction.user.mention} → {ticket_ch.mention}"
                )
            except discord.HTTPException:
                pass

        await interaction.response.send_message(
            f"✅ Твой тикет заявки на должность **{role_title}** создан: {ticket_ch.mention}",
            ephemeral=True,
        )


class StaffApplyView(discord.ui.View):
    """Persistent public recruitment panel in #набор-в-стафф (Helper only)."""

    def __init__(self, get_review_channel=None, review_view: StaffReviewView | None = None) -> None:
        super().__init__(timeout=None)
        self._get_review_channel = get_review_channel
        self.review_view = review_view or StaffReviewView()

    @discord.ui.button(
        label="Подать на Хелпера",
        emoji="🛡️",
        style=discord.ButtonStyle.primary,
        custom_id="staff:helper",
    )
    async def apply_helper(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(
            StaffApplyModal("helper", self._get_review_channel, self.review_view)
        )


class ModPromoteView(discord.ui.View):
    """Persistent Moderator promotion panel visible only in the Helper-only channel."""

    def __init__(self, get_review_channel=None, review_view: StaffReviewView | None = None) -> None:
        super().__init__(timeout=None)
        self._get_review_channel = get_review_channel
        self.review_view = review_view or StaffReviewView()

    @discord.ui.button(
        label="Подать на Модератора",
        emoji="⚔️",
        style=discord.ButtonStyle.success,
        custom_id="staff:moderator",
    )
    async def apply_mod(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        member = interaction.guild.get_member(interaction.user.id) if interaction.guild else None
        is_helper = bool(
            member
            and any(r.id in (HELPER_ROLE_ID, SR_HELPER_ROLE_ID, DEV_ROLE_ID) for r in member.roles)
        )
        if not is_helper and not (member and member.guild_permissions.administrator):
            await interaction.response.send_message(
                "Подать на Модератора могут только действующие Хелперы.",
                ephemeral=True,
            )
            return
        await interaction.response.send_modal(
            StaffApplyModal("moderator", self._get_review_channel, self.review_view)
        )


def attach_staff_handlers(client: discord.Client, guild_id: int | None) -> None:
    """Attach staff recruitment panel and review channel setup."""
    apply_view: StaffApplyView | None = None

    async def get_or_create_review_channel(guild: discord.Guild | None) -> discord.TextChannel | None:
        if not guild:
            return None
        existing = discord.utils.get(guild.text_channels, name=REVIEW_CHANNEL_NAME)
        if existing:
            return existing
        overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True),
        }
        modlog = guild.get_channel(MODLOG_CHANNEL_ID)
        if isinstance(modlog, discord.TextChannel):
            for target, ow in modlog.overwrites.items():
                if isinstance(target, discord.Role) and target != guild.default_role and ow.view_channel:
                    overwrites[target] = discord.PermissionOverwrite(
                        view_channel=True, send_messages=True, read_message_history=True
                    )
        category = guild.get_channel(LOGS_CATEGORY_ID)
        created = await guild.create_text_channel(
            REVIEW_CHANNEL_NAME,
            category=category if isinstance(category, discord.CategoryChannel) else None,
            overwrites=overwrites,
            topic="▸ ᴩᴀᴄᴄʍᴏᴛᴩᴇниᴇ зᴀяʙᴏᴋ ɴᴀ хᴇᴧᴨᴇᴩᴀ и ʍᴏдᴇᴩᴀᴛᴏᴩᴀ",
            reason="Private staff application review channel",
        )
        print(f"Created staff review channel: {created.name} ({created.id})", flush=True)
        return created

    async def get_or_create_apply_channel(guild: discord.Guild | None) -> discord.TextChannel | None:
        if not guild:
            return None
        existing = discord.utils.get(guild.text_channels, name=APPLY_CHANNEL_NAME)
        if existing:
            return existing
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=False,
                send_messages_in_threads=False,
                create_public_threads=False,
                create_private_threads=False,
            ),
            guild.me: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=True,
                embed_links=True,
            ),
        }
        category = guild.get_channel(CHAT_CATEGORY_ID)
        created = await guild.create_text_channel(
            APPLY_CHANNEL_NAME,
            category=category if isinstance(category, discord.CategoryChannel) else None,
            overwrites=overwrites,
            topic="▸ ɴᴀбᴏᴩ ʙ ᴋᴏʍᴀɴду ᴄᴇᴩʙᴇᴩᴀ · хᴇᴧᴨᴇᴩ и ʍᴏдᴇᴩᴀᴛᴏᴩ",
            reason="Public staff recruitment channel",
        )
        print(f"Created staff apply channel: {created.name} ({created.id})", flush=True)
        return created

    async def get_or_create_promote_channel(guild: discord.Guild | None) -> discord.TextChannel | None:
        if not guild:
            return None
        existing = discord.utils.get(guild.text_channels, name=PROMOTE_CHANNEL_NAME)
        if existing:
            return existing
        overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(view_channel=False),
            guild.me: discord.PermissionOverwrite(view_channel=True, send_messages=True, embed_links=True),
        }
        for rid in (HELPER_ROLE_ID, SR_HELPER_ROLE_ID, DEV_ROLE_ID):
            role = guild.get_role(rid)
            if role:
                overwrites[role] = discord.PermissionOverwrite(
                    view_channel=True, send_messages=False, read_message_history=True
                )
        modlog = guild.get_channel(MODLOG_CHANNEL_ID)
        if isinstance(modlog, discord.TextChannel):
            for target, ow in modlog.overwrites.items():
                if isinstance(target, discord.Role) and target != guild.default_role and ow.view_channel:
                    overwrites[target] = discord.PermissionOverwrite(
                        view_channel=True, send_messages=False, read_message_history=True
                    )
        category = guild.get_channel(LOGS_CATEGORY_ID)
        created = await guild.create_text_channel(
            PROMOTE_CHANNEL_NAME,
            category=category if isinstance(category, discord.CategoryChannel) else None,
            overwrites=overwrites,
            topic="▸ ᴨᴏʙыɯᴇниᴇ ᴄ хᴇᴧᴨᴇᴩᴀ дᴏ ʍᴏдᴇᴩᴀᴛᴏᴩᴀ (2–3 нᴇдᴇᴧи нᴀ дᴏᴧжнᴏᴄᴛи)",
            reason="Helper-only Moderator promotion channel",
        )
        print(f"Created helper-only promote channel: {created.name} ({created.id})", flush=True)
        return created

    async def ensure_staff_panel() -> None:
        nonlocal apply_view
        if apply_view is None:
            review_view = StaffReviewView()
            apply_view = StaffApplyView(get_or_create_review_channel, review_view)
            promote_view = ModPromoteView(get_or_create_review_channel, review_view)
            client.add_view(apply_view)
            client.add_view(promote_view)
            client.add_view(review_view)

        gid = guild_id or (client.guilds[0].id if client.guilds else None)
        guild = client.get_guild(gid) if gid else None
        await get_or_create_review_channel(guild)
        apply_ch = await get_or_create_apply_channel(guild)
        promote_ch = await get_or_create_promote_channel(guild)

        if promote_ch:
            try:
                async for msg in promote_ch.history(limit=15):
                    if msg.author.id == client.user.id and msg.embeds:
                        break
                else:
                    p_embed = discord.Embed(
                        title="⚔️ Повышение до Модератора",
                        description=(
                            "Этот канал видят только действующие **Хелперы** и администрация.\n\n"
                            "▸ Подать заявку на повышение можно после **2–3 недель** работы на должности Хелпера.\n"
                            "▸ По усмотрению администрации повышение возможно раньше.\n\n"
                            "**Права Модератора:** полный контроль порядка на сервере (чаты и голосовые каналы)."
                        ),
                        colour=discord.Colour.green(),
                    )
                    await promote_ch.send(embed=p_embed, view=ModPromoteView(get_or_create_review_channel, StaffReviewView()))
                    print("Posted moderator promotion panel", flush=True)
            except discord.HTTPException as exc:
                print(f"Promote panel skipped: {exc}", flush=True)

        if not apply_ch:
            return
        try:
            async for msg in apply_ch.history(limit=15):
                if msg.author.id == client.user.id and msg.embeds:
                    return
            embed = discord.Embed(
                title="📝 Набор в команду модерации LUNARY | RU",
                description=(
                    "Хочешь помогать развивать сервер и следить за порядком? Подай заявку на **Хелпера**!\n\n"
                    "**🛡️ Хелпер**\n"
                    "▸ Следит за порядком в текстовых чатах\n"
                    "▸ Удаляет сообщения, нарушающие правила сервера\n"
                    "▸ Выдаёт муты нарушителям **только в чате** (в войсах не модерирует)\n\n"
                    "-# Повышение до Модератора открывается после 2–3 недель работы на должности Хелпера (либо раньше по усмотрению администрации)."
                ),
                colour=discord.Colour.blurple(),
            )
            embed.set_footer(text="Заявки рассматривает разработчик и старшая администрация")
            await apply_ch.send(embed=embed, view=apply_view)
            print("Posted staff recruitment panel", flush=True)
        except discord.HTTPException as exc:
            print(f"Staff panel skipped: {exc}", flush=True)

    client._ensure_staff_panel = ensure_staff_panel  # type: ignore[attr-defined]
