"""Community features: LFG quick-finder, read-only LFG feed with auto-clean, tickets (support & ideas), and welcome cards."""
from __future__ import annotations

import asyncio
import datetime as dt
import discord

CHAT_CATEGORY_ID = 1340630610233786369    # 💬 ▸ ʟᴜɴᴀʀʏ // чᴀᴛ
LFG_CHANNEL_ID = 1576000009021956106      # 🎮・ᴨᴏиᴄᴋ-иᴦᴩᴏᴋᴏʙ
LFG_FEED_NAME = "📋・зᴀяʙᴋи-иᴦᴩᴏᴋᴏʙ"
TICKETS_CHANNEL_NAME = "🎫・ᴨᴏддᴇᴩжᴋᴀ-и-идᴇи"
IDEAS_CHANNEL_NAME = "💡・идᴇи"
DEV_ROLE_ID = 1340630544953638963
MODLOG_CHANNEL_ID = 1576342760439545956   # 🛡️・ʍод-ᴧᴏᴦ (source of staff roles)
WELCOME_CHANNEL_ID = 1340630622556786760  # 👋・ᴨᴩиʙᴇᴛ
RULES_CHANNEL_ID = 1310025951677120598    # 📜・ᴨᴩᴀʙиᴧᴀ
ROLES_CHANNEL_ID = 1576016781347135758    # 🎭・ᴩᴏᴧи
CHAT_CHANNEL_ID = 1576376611727474710     # 💬・чᴀᴛ
VOICE_CREATE_ID = 1576365255540609195     # ➕・ᴄᴏздᴀᴛь-ʙᴏйᴄ

REPLY_TEMPLATE = "привет я с LUNARY откликнулся по твоей заявке, идем играть?"
LFG_MAX_AGE_HOURS = 12


def _extract_lfg_author(message: discord.Message | None) -> int | None:
    if not message or not message.embeds:
        return None
    for f in message.embeds[0].fields:
        if f.name == "Игрок" and f.value and f.value.startswith("<@") and f.value.endswith(">"):
            digits = f.value.strip("<@!>")
            if digits.isdigit():
                return int(digits)
    return None


class LFGCardView(discord.ui.View):
    """Buttons under a published LFG ticket (respond + close + optional voice link)."""

    def __init__(self, author_id: int | None = None, guild_id: int | None = None, voice_id: int | None = None):
        super().__init__(timeout=None)
        if guild_id and voice_id:
            self.add_item(
                discord.ui.Button(
                    label="Зайти в войс",
                    emoji="🔊",
                    style=discord.ButtonStyle.link,
                    url=f"https://discord.com/channels/{guild_id}/{voice_id}",
                )
            )

    @discord.ui.button(
        label="Откликнуться",
        emoji="💬",
        style=discord.ButtonStyle.primary,
        custom_id="lfg:respond",
    )
    async def respond(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        author_id = _extract_lfg_author(interaction.message)
        view = discord.ui.View(timeout=900)
        if author_id:
            view.add_item(
                discord.ui.Button(
                    label="Открыть чат с автором",
                    emoji="✉️",
                    style=discord.ButtonStyle.link,
                    url=f"https://discord.com/users/{author_id}",
                )
            )

        await interaction.response.send_message(
            f"Скопируй сообщение и отправь автору в ЛС:\n"
            f"```{REPLY_TEMPLATE}```",
            view=view,
            ephemeral=True,
        )

        if author_id and author_id != interaction.user.id and interaction.guild:
            author_member = interaction.guild.get_member(author_id)
            if author_member:
                try:
                    await author_member.send(
                        f"🎮 **{interaction.user.display_name}** ({interaction.user.mention}) "
                        f"откликнулся(ась) на твою заявку на сервере **{interaction.guild.name}**!"
                    )
                except discord.HTTPException:
                    pass

    @discord.ui.button(
        label="Закрыть заявку",
        emoji="✅",
        style=discord.ButtonStyle.secondary,
        custom_id="lfg:close",
    )
    async def close_lfg(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        author_id = _extract_lfg_author(interaction.message)
        member = interaction.guild.get_member(interaction.user.id) if interaction.guild else None
        is_mod = bool(member and member.guild_permissions.manage_messages)
        if author_id != interaction.user.id and not is_mod:
            await interaction.response.send_message(
                "Закрыть заявку может только её автор.", ephemeral=True
            )
            return
        await interaction.response.send_message("✅ Заявка закрыта и удалена.", ephemeral=True)
        if interaction.message:
            try:
                await interaction.message.delete()
            except discord.HTTPException:
                pass


class LFGModal(discord.ui.Modal, title="Поиск тиммейтов"):
    game = discord.ui.TextInput(
        label="Во что играем?",
        placeholder="Например: CS2, Dota 2, Minecraft, Valorant",
        min_length=2,
        max_length=50,
    )
    slots = discord.ui.TextInput(
        label="Сколько человек нужно?",
        placeholder="Например: +2",
        min_length=1,
        max_length=20,
    )
    note = discord.ui.TextInput(
        label="Комментарий / ранг / режим",
        style=discord.TextStyle.paragraph,
        placeholder="Например: премьер 10к+, по фану, с микро",
        required=False,
        max_length=250,
    )

    def __init__(self, get_feed_channel):
        super().__init__()
        self._get_feed_channel = get_feed_channel

    async def on_submit(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        member = guild.get_member(interaction.user.id) if guild else None
        vc = member.voice.channel if (member and member.voice) else None

        embed = discord.Embed(
            title=f"🎯 Поиск команды: {self.game.value.strip()}",
            colour=discord.Colour.green(),
        )
        embed.set_author(
            name=interaction.user.display_name,
            icon_url=interaction.user.display_avatar.url,
        )
        embed.add_field(name="Игрок", value=interaction.user.mention, inline=True)
        embed.add_field(name="Нужно", value=self.slots.value.strip(), inline=True)
        if vc:
            embed.add_field(name="Голосовой канал", value=vc.mention, inline=True)
        if self.note.value and self.note.value.strip():
            embed.add_field(name="Комментарий", value=self.note.value.strip(), inline=False)
        embed.set_footer(text="Нажми «Откликнуться» ниже или заходи в войс")

        card_view = LFGCardView(
            author_id=interaction.user.id,
            guild_id=guild.id if guild else None,
            voice_id=vc.id if vc else None,
        )

        feed_ch = await self._get_feed_channel(guild)
        target_ch = feed_ch or interaction.channel
        if isinstance(target_ch, (discord.TextChannel, discord.Thread)):
            msg = await target_ch.send(embed=embed, view=card_view)
            await interaction.response.send_message(
                f"✅ Заявка опубликована в {target_ch.mention}: {msg.jump_url}",
                ephemeral=True,
            )
        else:
            await interaction.response.send_message(embed=embed, view=card_view)


class LFGPanel(discord.ui.View):
    """Persistent button in #поиск-игроков to create formatted LFG tickets."""

    def __init__(self, get_feed_channel=None) -> None:
        super().__init__(timeout=None)
        self._get_feed_channel = get_feed_channel

    @discord.ui.button(
        label="Найти тиммейтов",
        emoji="🎯",
        style=discord.ButtonStyle.success,
        custom_id="lfg:create",
    )
    async def open_lfg(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(LFGModal(self._get_feed_channel))


# ------------------------------------------------------------------ tickets (support & ideas)
class TicketCloseView(discord.ui.View):
    """Persistent close button inside each private ticket channel."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Закрыть тикет",
        emoji="🔒",
        style=discord.ButtonStyle.danger,
        custom_id="ticket:close",
    )
    async def close_ticket(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        ch = interaction.channel
        if not isinstance(ch, discord.TextChannel) or not (
            ch.name.startswith("🎫-") or ch.name.startswith("💡-")
        ):
            await interaction.response.send_message(
                "Эта кнопка работает только внутри канала тикета.", ephemeral=True
            )
            return
        member = interaction.guild.get_member(interaction.user.id) if interaction.guild else None
        is_dev = bool(member and any(r.id == DEV_ROLE_ID for r in member.roles))
        if not is_dev:
            await interaction.response.send_message(
                "Закрывать тикеты может только разработчик.", ephemeral=True
            )
            return
        await interaction.response.send_message("🔒 Тикет закрывается...", ephemeral=True)
        await asyncio.sleep(1.5)
        try:
            await ch.delete(reason=f"Ticket closed by developer {interaction.user}")
        except discord.HTTPException:
            pass


class TicketModal(discord.ui.Modal, title="🎫 Обращение в поддержку"):
    subject = discord.ui.TextInput(
        label="Тема",
        placeholder="Кратко опиши суть обращения или жалобы",
        min_length=3,
        max_length=80,
    )
    details = discord.ui.TextInput(
        label="Подробности",
        style=discord.TextStyle.paragraph,
        placeholder="Опиши ситуацию детально",
        min_length=5,
        max_length=1000,
    )

    def __init__(self, close_view: TicketCloseView):
        super().__init__()
        self.close_view = close_view

    async def on_submit(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        if not guild:
            return
        safe_nick = "".join(c for c in interaction.user.name.lower() if c.isalnum() or c in "-_")[:18] or str(interaction.user.id)[-4:]
        ch_name = f"🎫-поддержка-{safe_nick}"

        overwrites: dict[discord.Role | discord.Member, discord.PermissionOverwrite] = {
            guild.default_role: discord.PermissionOverwrite(
                view_channel=True,
                send_messages=False,
                send_messages_in_threads=False,
                create_public_threads=False,
                create_private_threads=False,
            ),
            interaction.user: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, read_message_history=True, attach_files=True
            ),
            guild.me: discord.PermissionOverwrite(
                view_channel=True, send_messages=True, manage_channels=True, embed_links=True
            ),
        }
        modlog = guild.get_channel(MODLOG_CHANNEL_ID)
        if isinstance(modlog, discord.TextChannel):
            for target, ow in modlog.overwrites.items():
                if isinstance(target, discord.Role) and target != guild.default_role and ow.view_channel:
                    overwrites[target] = discord.PermissionOverwrite(
                        view_channel=True, send_messages=True, read_message_history=True
                    )

        category = guild.get_channel(CHAT_CATEGORY_ID)
        created = await guild.create_text_channel(
            ch_name,
            category=category if isinstance(category, discord.CategoryChannel) else None,
            overwrites=overwrites,
            reason=f"Public-view support ticket by {interaction.user}",
        )

        embed = discord.Embed(title="🎫 Обращение в поддержку", colour=discord.Colour.red())
        embed.add_field(name="Автор", value=interaction.user.mention, inline=True)
        embed.add_field(name="Тема", value=self.subject.value.strip(), inline=True)
        embed.add_field(name="Описание", value=self.details.value.strip(), inline=False)
        embed.set_footer(text="Видно всем, но писать могут только автор и администрация")

        await created.send(content=interaction.user.mention, embed=embed, view=self.close_view)
        await interaction.response.send_message(
            f"✅ Тикет создан: {created.mention}", ephemeral=True
        )


class IdeaModal(discord.ui.Modal, title="💡 Предложить идею"):
    subject = discord.ui.TextInput(
        label="Название идеи",
        placeholder="Кратко: что добавить или улучшить?",
        min_length=3,
        max_length=80,
    )
    details = discord.ui.TextInput(
        label="Описание",
        style=discord.TextStyle.paragraph,
        placeholder="Расскажи подробнее, как это должно работать",
        min_length=5,
        max_length=1000,
    )

    def __init__(self, get_ideas_channel):
        super().__init__()
        self._get_ideas_channel = get_ideas_channel

    async def on_submit(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        ideas_ch = await self._get_ideas_channel(guild)
        if not ideas_ch:
            await interaction.response.send_message("Не удалось найти канал идей.", ephemeral=True)
            return
        embed = discord.Embed(
            title=f"💡 {self.subject.value.strip()}",
            description=self.details.value.strip(),
            colour=discord.Colour.gold(),
        )
        embed.set_author(
            name=interaction.user.display_name,
            icon_url=interaction.user.display_avatar.url,
        )
        embed.add_field(name="Автор", value=interaction.user.mention, inline=True)
        embed.set_footer(text="Голосуй реакциями 👍 или 👎")
        msg = await ideas_ch.send(embed=embed)
        for emoji in ("👍", "👎"):
            try:
                await msg.add_reaction(emoji)
            except discord.HTTPException:
                pass
        await interaction.response.send_message(
            f"✅ Идея опубликована в {ideas_ch.mention}: {msg.jump_url}",
            ephemeral=True,
        )


class TicketLauncherView(discord.ui.View):
    """Persistent panel in #поддержка-и-идеи with Support ticket and public Idea buttons."""

    def __init__(self, close_view: TicketCloseView | None = None, get_ideas_channel=None) -> None:
        super().__init__(timeout=None)
        self.close_view = close_view or TicketCloseView()
        self._get_ideas_channel = get_ideas_channel

    @discord.ui.button(
        label="Поддержка / Жалоба",
        emoji="🎫",
        style=discord.ButtonStyle.danger,
        custom_id="ticket:support",
    )
    async def support_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(TicketModal(self.close_view))

    @discord.ui.button(
        label="Предложить идею",
        emoji="💡",
        style=discord.ButtonStyle.primary,
        custom_id="ticket:idea",
    )
    async def idea_btn(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_modal(IdeaModal(self._get_ideas_channel))


def attach_community_handlers(client: discord.Client, guild_id: int | None) -> None:
    """Attach LFG panel, read-only LFG feed with auto-clean, ticket system, and welcome cards."""
    state: dict[str, int | None] = {"feed_channel_id": None}
    lfg_view: LFGPanel | None = None
    cleanup_started = False

    async def get_or_create_feed_channel(guild: discord.Guild | None) -> discord.TextChannel | None:
        if not guild:
            return None
        fid = state.get("feed_channel_id")
        if fid:
            ch = guild.get_channel(fid)
            if isinstance(ch, discord.TextChannel):
                return ch
        existing = discord.utils.get(guild.text_channels, name=LFG_FEED_NAME)
        if existing:
            state["feed_channel_id"] = existing.id
            return existing
        category = guild.get_channel(CHAT_CATEGORY_ID)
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
        created = await guild.create_text_channel(
            LFG_FEED_NAME,
            category=category if isinstance(category, discord.CategoryChannel) else None,
            topic="▸ ᴀᴋᴛуᴀᴧьныᴇ зᴀяʙᴋи нᴀ ᴨᴏиᴄᴋ ᴛиʍʍᴇйᴛᴏʙ (ᴨиɯᴇᴛ ᴛᴏᴧьᴋᴏ бᴏᴛ)",
            overwrites=overwrites,
            reason="Read-only LFG tickets feed",
        )
        state["feed_channel_id"] = created.id
        return created

    async def get_or_create_ideas_channel(guild: discord.Guild | None) -> discord.TextChannel | None:
        if not guild:
            return None
        existing = discord.utils.get(guild.text_channels, name=IDEAS_CHANNEL_NAME)
        if existing:
            return existing
        category = guild.get_channel(CHAT_CATEGORY_ID)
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
                add_reactions=True,
            ),
        }
        created = await guild.create_text_channel(
            IDEAS_CHANNEL_NAME,
            category=category if isinstance(category, discord.CategoryChannel) else None,
            topic="▸ идᴇи и ᴨᴩᴇдᴧᴏжᴇния дᴧя ᴄᴇᴩʙᴇᴩᴀ · ᴦᴏᴧᴏᴄуй 👍 / 👎",
            overwrites=overwrites,
            reason="Public read-only ideas feed",
        )
        print(f"Created ideas channel: {created.name} ({created.id})", flush=True)
        return created

    async def get_or_create_tickets_channel(guild: discord.Guild | None) -> discord.TextChannel | None:
        if not guild:
            return None
        existing = discord.utils.get(guild.text_channels, name=TICKETS_CHANNEL_NAME)
        if existing:
            return existing
        category = guild.get_channel(CHAT_CATEGORY_ID)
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
        created = await guild.create_text_channel(
            TICKETS_CHANNEL_NAME,
            category=category if isinstance(category, discord.CategoryChannel) else None,
            topic="▸ ᴨᴏддᴇᴩжᴋᴀ · жᴀᴧᴏбы · идᴇи дᴧя ᴄᴇᴩʙᴇᴩᴀ (ᴨᴩиʙᴀᴛныᴇ ᴛиᴋᴇᴛы)",
            overwrites=overwrites,
            reason="Support and ideas ticket launcher",
        )
        print(f"Created tickets channel: {created.name} ({created.id})", flush=True)
        return created

    async def lfg_cleanup_loop() -> None:
        while True:
            await asyncio.sleep(900)
            try:
                gid = guild_id or (client.guilds[0].id if client.guilds else None)
                guild = client.get_guild(gid) if gid else None
                feed_ch = await get_or_create_feed_channel(guild)
                if not feed_ch:
                    continue
                cutoff = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=LFG_MAX_AGE_HOURS)
                async for msg in feed_ch.history(limit=50):
                    if msg.created_at < cutoff:
                        try:
                            await msg.delete()
                        except discord.HTTPException:
                            pass
            except Exception as exc:
                print(f"LFG cleanup error: {exc}", flush=True)

    async def ensure_lfg_panel() -> None:
        nonlocal lfg_view, cleanup_started
        if lfg_view is None:
            close_view = TicketCloseView()
            lfg_view = LFGPanel(get_or_create_feed_channel)
            client.add_view(lfg_view)
            client.add_view(LFGCardView())
            client.add_view(TicketLauncherView(close_view, get_or_create_ideas_channel))
            client.add_view(close_view)

        gid = guild_id or (client.guilds[0].id if client.guilds else None)
        guild = client.get_guild(gid) if gid else None
        feed_ch = await get_or_create_feed_channel(guild)
        ideas_ch = await get_or_create_ideas_channel(guild)
        tickets_ch = await get_or_create_tickets_channel(guild)

        if not cleanup_started:
            cleanup_started = True
            client.loop.create_task(lfg_cleanup_loop())

        if tickets_ch:
            try:
                async for msg in tickets_ch.history(limit=15):
                    if msg.author.id == client.user.id and msg.embeds:
                        break
                else:
                    ideas_ref = ideas_ch.mention if ideas_ch else f"`#{IDEAS_CHANNEL_NAME}`"
                    t_embed = discord.Embed(
                        title="🎫 Поддержка и идеи",
                        description=(
                            "Нужна помощь, хочешь сообщить о нарушении или предложить идею для сервера?\n\n"
                            "▸ **🎫 Поддержка / Жалоба** — создаёт тикет (виден всем, но писать могут только ты и администрация)\n"
                            f"▸ **💡 Предложить идею** — сразу публикует идею в {ideas_ref} для голосования 👍 / 👎"
                        ),
                        colour=discord.Colour.blurple(),
                    )
                    await tickets_ch.send(embed=t_embed, view=TicketLauncherView(get_ideas_channel=get_or_create_ideas_channel))
                    print("Posted ticket launcher panel", flush=True)
            except discord.HTTPException as exc:
                print(f"Ticket panel skipped: {exc}", flush=True)

        ch = client.get_channel(LFG_CHANNEL_ID)
        if not isinstance(ch, discord.TextChannel):
            return
        try:
            async for msg in ch.history(limit=25):
                if (
                    msg.author.id == client.user.id
                    and msg.embeds
                    and msg.embeds[0].title == "🎯 Быстрый поиск тиммейтов"
                ):
                    return
            feed_mention = feed_ch.mention if feed_ch else ch.mention
            embed = discord.Embed(
                title="🎯 Быстрый поиск тиммейтов",
                description=(
                    "Нажми на кнопку ниже, чтобы создать заявку на поиск тиммейтов.\n"
                    f"Готовые заявки публикуются в {feed_mention} с кнопкой отклика"
                    f" и ссылкой на твой войс (если ты в нём сидишь, например из <#{VOICE_CREATE_ID}>)."
                ),
                colour=discord.Colour.green(),
            )
            await ch.send(embed=embed, view=lfg_view)
        except discord.HTTPException as exc:
            print(f"LFG panel setup skipped: {exc}", flush=True)

    client._ensure_lfg_panel = ensure_lfg_panel  # type: ignore[attr-defined]

    @client.event
    async def on_member_join(member: discord.Member) -> None:
        if guild_id and member.guild.id != guild_id:
            return
        ch = member.guild.get_channel(WELCOME_CHANNEL_ID)
        if not isinstance(ch, discord.TextChannel):
            return
        embed = discord.Embed(
            title="👋 Добро пожаловать в LUNARY | RU!",
            description=(
                f"Рады видеть тебя, {member.mention}! 🌙\n\n"
                f"▸ Ознакомься с правилами: <#{RULES_CHANNEL_ID}>\n"
                f"▸ Выбери игровые роли: <#{ROLES_CHANNEL_ID}>\n"
                f"▸ Залетай в общий чат: <#{CHAT_CHANNEL_ID}>\n"
                f"▸ Создай свой войс: <#{VOICE_CREATE_ID}>"
            ),
            colour=discord.Colour.purple(),
        )
        embed.set_thumbnail(url=member.display_avatar.url)
        embed.set_footer(text=f"Участников на сервере: {member.guild.member_count}")
        try:
            await ch.send(content=member.mention, embed=embed)
        except discord.HTTPException as exc:
            print(f"Welcome send failed: {exc}", flush=True)
