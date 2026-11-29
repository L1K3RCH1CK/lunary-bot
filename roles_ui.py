"""Persistent role-picker UI: three buttons that open a select menu.

Registered as a persistent view by games_bot, so the buttons keep working after
a restart. Game roles toggle; age and gender are exclusive (one at a time).
"""
from __future__ import annotations

import discord

GAME_ROLES = {
    "Counter-Strike 2": 1353135886870511669,
    "Minecraft": 1353135894177251488,
    "Dota 2": 1353135896769331315,
    "Rust": 1353142673166569494,
    "Genshin Impact": 1353142543704920064,
    "Fortnite": 1353135898329485433,
    "Roblox": 1353135897574379561,
    "R.E.P.O": 1353135724035178506,
    "Прочие игры": 1353135891593298002,
}

REASON = "Self-assign via role panel"


class RoleSelectView(discord.ui.View):
    def __init__(self, mapping: dict[str, int], *, exclusive: bool, placeholder: str):
        super().__init__(timeout=900)
        self.mapping = mapping
        self.exclusive = exclusive
        options = [discord.SelectOption(label=name, value=str(rid))
                   for name, rid in mapping.items()]
        select = discord.ui.Select(
            placeholder=placeholder,
            options=options,
            min_values=1 if exclusive else 0,
            max_values=1 if exclusive else len(options),
        )
        select.callback = self.on_pick
        self.add_item(select)

    async def on_pick(self, interaction: discord.Interaction) -> None:
        guild = interaction.guild
        member = guild.get_member(interaction.user.id) if guild else None
        if member is None:
            await interaction.response.send_message(
                "Не получилось найти тебя на сервере.", ephemeral=True)
            return

        desired = {int(v) for v in (interaction.data or {}).get("values", [])}
        current = {r.id for r in member.roles}

        to_add, to_remove = [], []
        for name, rid in self.mapping.items():
            want = rid in desired
            if want and rid not in current:
                to_add.append(rid)
            elif not want and rid in current:
                to_remove.append(rid)

        add_roles = [r for r in (guild.get_role(i) for i in to_add) if r]
        rem_roles = [r for r in (guild.get_role(i) for i in to_remove) if r]

        try:
            if rem_roles:
                await member.remove_roles(*rem_roles, reason=REASON)
            if add_roles:
                await member.add_roles(*add_roles, reason=REASON)
        except discord.Forbidden:
            await interaction.response.send_message(
                "Не хватает прав: моя роль должна быть выше выдаваемых. "
                "Напиши администрации.", ephemeral=True)
            return
        except discord.HTTPException as exc:
            await interaction.response.send_message(
                f"Discord отклонил изменение: {exc.status}", ephemeral=True)
            return

        lines = []
        if add_roles:
            lines.append("**Выдано:** " + ", ".join(r.name for r in add_roles))
        if rem_roles:
            lines.append("**Снято:** " + ", ".join(r.name for r in rem_roles))
        if not lines:
            lines.append("Ничего не изменилось.")
        self.stop()
        await interaction.response.send_message(
            "\n".join(lines), ephemeral=True, allowed_mentions=discord.AllowedMentions.none())


class RolesPanel(discord.ui.View):
    """Posted once in the roles channel; custom_ids must stay stable."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Игровые роли", emoji="🎮",
                       style=discord.ButtonStyle.primary, custom_id="roles:games")
    async def games(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_message(
            embed=discord.Embed(
                title="🎮 Игровые роли",
                description="Отметь игры, в которые играешь — можно выбрать несколько.\n"
                            "Открывает тематические каналы и пинги по играм.",
                colour=discord.Colour.blurple()),
            view=RoleSelectView(GAME_ROLES, exclusive=False,
                                placeholder="Выбери игры"),
            ephemeral=True)


if __name__ == "__main__":
    print("game roles:", len(GAME_ROLES))
    print(RolesPanel().to_components())
