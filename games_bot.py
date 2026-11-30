"""Mini-games bot (long-running). Structure is owned by games_setup.py.

Games: викторина, угадай число, виселица, крестики-нолики, монетка, кубик, рекорды.
Keeps a live leaderboard in the records channel.
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
import random

import discord
from discord import app_commands

from common import OUT, REST, get_guild_id, load_token
from community_features import attach_community_handlers
from moderation import attach_moderation_handlers
from ranking import attach_ranking_handlers
from roles_ui import RolesPanel
from staff_applications import attach_staff_handlers
from stats_channels import attach_stats_handlers, stats_loop
from voice_channels import attach_voice_handlers

SCORES = OUT / "scores.json"
DAILY_STATE = OUT / "daily.json"
LB_STATE = OUT / "leaderboard_msg.json"
RECORDS_NAME = "🏆・ᴩᴇᴋᴏᴩды"
MINIGAMES_FORUM_ID = 1576343112895168713
MEDALS = ["🥇", "🥈", "🥉"]

TRIVIA = [
    ("Какая планета ближе всего к Солнцу?", ["Меркурий", "Венера", "Марс", "Земля"], 0),
    ("Сколько сторон у шестиугольника?", ["5", "6", "7", "8"], 1),
    ("Какой химический символ у золота?", ["Ag", "Au", "Fe", "Cu"], 1),
    ("Столица Японии?", ["Осака", "Киото", "Токио", "Сеул"], 2),
    ("Какой газ преобладает в атмосфере Земли?", ["Кислород", "Азот", "Водород", "Аргон"], 1),
    ("Сколько байт в одном килобайте (по двоичной системе)?", ["1000", "1024", "512", "2048"], 1),
    ("В каком году человек впервые полетел в космос?", ["1957", "1961", "1965", "1969"], 1),
    ("Сколько костей в теле взрослого человека?", ["186", "206", "226", "246"], 1),
    ("Какой язык программирования создал Гвидо ван Россум?", ["Java", "Python", "Ruby", "C#"], 1),
    ("Сколько минут в сутках?", ["1200", "1440", "1600", "1800"], 1),
    ("Как называется родной мир в игре Minecraft (по умолчанию)?", ["Незер", "Обычный мир (Overworld)", "Край", "Эфир"], 1),
    ("Сколько игроков в стандартной команде в Counter-Strike 2?", ["4", "5", "6", "7"], 1),
    ("Какой компании принадлежит игра Dota 2?", ["Riot Games", "Valve", "Blizzard", "Epic Games"], 1),
    ("Как зовут главного героя серии «Ведьмак»?", ["Цири", "Весемир", "Геральт", "Лютик"], 2),
    ("Что нужно для крафта блока ТНТ в Minecraft?", ["Порох (5) и песок (4)", "Уголь (4) и песок (5)", "Порох (4) и камень (5)", "Железо (5) и песок (4)"], 0),
    ("Какая игра стала победителем The Game Awards 2023 в категории «Игра года»?", ["Alan Wake 2", "Baldur's Gate 3", "Zelda: Tears of the Kingdom", "Spider-Man 2"], 1),
    ("Что означает аббревиатура FPS в играх?", ["First Person Shooter / Frames Per Second", "Fast Play System", "Full Pixel Screen", "Final Point Score"], 0),
    ("Какой элемент таблицы Менделеева обозначается буквой O?", ["Олово", "Осмий", "Кислород", "Золото"], 2),
    ("Самая большая планета Солнечной системы?", ["Сатурн", "Юпитер", "Уран", "Нептун"], 1),
    ("Какой океан самый глубокий на Земле?", ["Атлантический", "Индийский", "Тихий", "Северный Ледовитый"], 2),
    ("Сколько бит в одном байте?", ["4", "8", "16", "32"], 1),
    ("Какой порт по умолчанию использует протокол HTTPS?", ["80", "22", "443", "8080"], 2),
    ("В каком городе находится штаб-квартира Discord?", ["Нью-Йорк", "Сан-Франциско", "Сиэтл", "Лос-Анджелес"], 1),
    ("Сколько струн у классической гитары?", ["4", "5", "6", "7"], 2),
    ("Какое животное самое быстрое на суше?", ["Лев", "Гепард", "Антилопа", "Сокол"], 1),
    ("Как называется спутник Земли?", ["Фобос", "Европа", "Луна", "Титан"], 2),
    ("Сколько градусов в прямом углу?", ["45", "90", "120", "180"], 1),
    ("Какая страна является родиной пиццы?", ["Франция", "Испания", "Италия", "Греция"], 2),
    ("Какой металл жидкий при комнатной температуре?", ["Свинец", "Ртуть", "Алюминий", "Натрий"], 1),
    ("Кто написал роман «Преступление и наказание»?", ["Толстой", "Достоевский", "Тургенев", "Гоголь"], 1),
    ("Какой цвет получается при смешении синего и жёлтого?", ["Фиолетовый", "Зелёный", "Оранжевый", "Коричневый"], 1),
    ("Сколько континентов на Земле (по классической модели)?", ["5", "6", "7", "8"], 2),
    ("Какая клавиша открывает диспетчер задач в Windows напрямую?", ["Ctrl+Shift+Esc", "Alt+F4", "Win+R", "Ctrl+C"], 0),
    ("Какой движок используется в игре Fortnite?", ["Unity", "Source 2", "Unreal Engine", "CryEngine"], 2),
    ("В каком году вышел официальный релиз Minecraft 1.0?", ["2009", "2011", "2013", "2015"], 1),
    ("Сколько карт в стандартной колоде для покера (без джокеров)?", ["36", "48", "52", "54"], 2),
    ("Какая валюта используется в Японии?", ["Юань", "Вона", "Иена", "Бат"], 2),
    ("Какой орган человека перекачивает кровь?", ["Лёгкие", "Печень", "Сердце", "Почки"], 2),
    ("Сколько месяцев в году имеют 31 день?", ["5", "6", "7", "8"], 2),
    ("Какая самая высокая гора на Земле?", ["Килиманджаро", "Эльбрус", "Эверест (Джомолунгма)", "Монблан"], 2),
]

HANGMAN_WORDS = [
    ("КОСМОС", "пространство за пределами Земли"),
    ("ГИТАРА", "струнный музыкальный инструмент"),
    ("ПЛАНЕТА", "небесное тело на орбите звезды"),
    ("ДРАКОН", "мифическое крылатое существо"),
    ("РАКЕТА", "летательный аппарат для космоса"),
    ("МЕЛОДИЯ", "последовательность музыкальных звуков"),
    ("АПЕЛЬСИН", "оранжевый цитрусовый фрукт"),
    ("ЗАМОК", "средневековая укреплённая постройка"),
    ("ВУЛКАН", "огненная гора с кратером"),
    ("МОЛНИЯ", "электрический разряд в небе"),
    ("КОМПАС", "прибор для определения сторон света"),
    ("ПИРАМИДА", "древнее сооружение в Египте"),
    ("КРИСТАЛЛ", "прозрачный гранёный минерал"),
    ("ГОРИЗОНТ", "линия, где небо сходится с землёй"),
    ("ОКЕАН", "огромное водное пространство"),
    ("СНЕЖИНКА", "ледяной кристаллик зимой"),
]

HANGMAN_STAGES = [
    "```\n  +---+\n  |   |\n      |\n      |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n      |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n  |   |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n /|   |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n /|\\  |\n      |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n /|\\  |\n /    |\n      |\n=========```",
    "```\n  +---+\n  |   |\n  O   |\n /|\\  |\n / \\  |\n      |\n=========```",
]

DIRTY = {"v": False}


# ------------------------------------------------------------------ storage
def _load_scores() -> dict:
    if SCORES.exists():
        try:
            return json.loads(SCORES.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_scores(data: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    SCORES.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def _load_daily() -> dict:
    if DAILY_STATE.exists():
        try:
            return json.loads(DAILY_STATE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_daily(data: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    DAILY_STATE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def claim_daily_bonus(user_id: int, display_name: str) -> str:
    data = _load_daily()
    uid = str(user_id)
    now = dt.datetime.now(dt.timezone.utc)
    rec = data.get(uid, {})
    last_raw = rec.get("last")
    streak = int(rec.get("streak", 0))

    if last_raw:
        last_dt = dt.datetime.fromisoformat(last_raw)
        elapsed = (now - last_dt).total_seconds()
        if elapsed < 86400:
            rem = int(86400 - elapsed)
            hrs, mins = divmod(rem // 60, 60)
            return f"⏳ Ты уже забирал(а) бонус сегодня! Следующий через **{hrs} ч {mins} мин**."
        streak = streak + 1 if elapsed < 172800 else 1
    else:
        streak = 1

    pts = 3 if streak >= 7 else (2 if streak >= 3 else 1)
    data[uid] = {"last": now.isoformat(), "streak": streak}
    _save_daily(data)
    total = add_score(user_id, display_name, "Ежедневный бонус", pts)
    return (
        f"🎁 **Ежедневный бонус получен!** +{pts} б.\n"
        f"🔥 Серия дней подряд: **{streak}** · Баллов за бонусы: **{total}**"
    )


class DailyBonusView(discord.ui.View):
    """Persistent button under the leaderboard to claim daily bonus."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Забрать ежедневный бонус",
        emoji="🎁",
        style=discord.ButtonStyle.success,
        custom_id="daily:claim",
    )
    async def claim(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        msg = claim_daily_bonus(interaction.user.id, interaction.user.display_name)
        await interaction.response.send_message(msg, ephemeral=True)


def add_score(user_id: int, name: str, game: str, points: int = 1) -> int:
    data = _load_scores()
    rec = data.setdefault(str(user_id), {"name": name, "games": {}})
    rec["name"] = name
    rec["games"][game] = rec["games"].get(game, 0) + points
    _save_scores(data)
    DIRTY["v"] = True
    return rec["games"][game]


def leaderboard_embed() -> discord.Embed:
    data = _load_scores()
    embed = discord.Embed(title="🏆 Рекорды мини-игр", colour=discord.Colour.gold())
    if not data:
        embed.description = "Пока никто не играл. Начни с `/викторина`!"
        return embed
    ranked = sorted(data.items(),
                    key=lambda kv: sum(kv[1].get("games", {}).values()),
                    reverse=True)[:10]
    lines = []
    for i, (uid, rec) in enumerate(ranked):
        total = sum(rec.get("games", {}).values())
        badge = MEDALS[i] if i < len(MEDALS) else f"{i + 1}."
        games = ", ".join(f"{g}: {p}" for g, p in rec.get("games", {}).items())
        lines.append(f"{badge} **{rec.get('name', uid)}** — {total} б.\n-# {games}")
    embed.description = "\n".join(lines)
    embed.set_footer(text="Обновляется автоматически")
    return embed


def verdict(ok: bool) -> str:
    return random.choice(["✅ Верно!", "✅ Точно в цель!", "✅ Так и есть!"]) if ok else \
        random.choice(["❌ Мимо.", "❌ Не угадал.", "❌ Неправильно."])


# ------------------------------------------------------------------ trivia
class TriviaView(discord.ui.View):
    def __init__(self, question: str, options: list[str], correct: int, author: int):
        super().__init__(timeout=120)
        self.correct, self.author = correct, author
        self.answered = False
        letters = ["A", "B", "C", "D"]
        for i, opt in enumerate(options):
            self.add_item(self._button(i, f"{letters[i]}. {opt}"[:80]))

    def _button(self, idx: int, label: str) -> discord.ui.Button:
        btn = discord.ui.Button(label=label, style=discord.ButtonStyle.primary)

        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.author:
                await interaction.response.send_message(
                    "Это не твоя викторина — запусти свою: `/викторина`.", ephemeral=True)
                return
            if self.answered:
                await interaction.response.send_message("Уже отвечено.", ephemeral=True)
                return
            self.answered = True
            ok = idx == self.correct
            for i, child in enumerate(self.children):
                child.disabled = True
                if i == self.correct:
                    child.style = discord.ButtonStyle.success
                elif child is btn and not ok:
                    child.style = discord.ButtonStyle.danger
                else:
                    child.style = discord.ButtonStyle.secondary
            total = 0
            if ok:
                total = add_score(interaction.user.id, interaction.user.display_name,
                                  "Викторина", 1)
            await interaction.response.edit_message(view=self)
            if ok:
                await interaction.followup.send(
                    f"{verdict(True)} Всего баллов за викторину: **{total}**",
                    ephemeral=True)
            else:
                await interaction.followup.send(verdict(False), ephemeral=True)
            self.stop()

        btn.callback = cb
        return btn


# ------------------------------------------------------------------ hangman
class HangmanView(discord.ui.View):
    """Two Russian letter selects (16 + 16 letters; View allows <= 25 children)."""

    MAX_WRONG = 6
    LETTER_ROWS = ("АБВГДЕЖЗИЙКЛМНОП", "РСТУФХЦЧШЩЪЫЬЭЮЯ")

    def __init__(self, word: str, hint: str, author: int):
        super().__init__(timeout=300)
        self.word, self.hint, self.author = word, hint, author
        self.guessed: set[str] = set()
        self.wrong = 0
        self.over = False
        for i, group in enumerate(self.LETTER_ROWS):
            sel = discord.ui.Select(
                placeholder=f"Буквы {group[0]}–{group[-1]}",
                options=self._options(group), row=i)
            sel.callback = self._make_cb(i, group)
            self.add_item(sel)

    def _options(self, group: str) -> list[discord.SelectOption]:
        opts = []
        for ch in group:
            desc = None
            if ch in self.guessed:
                desc = "✓ есть в слове" if ch in self.word else "✗ мимо"
            opts.append(discord.SelectOption(label=ch, value=ch, description=desc))
        return opts

    def _make_cb(self, idx: int, group: str):
        async def cb(interaction: discord.Interaction):
            values = (interaction.data or {}).get("values") or []
            await self.pick(interaction, values[0] if values else None)
        return cb

    def mask(self) -> str:
        return " ".join(c if c in self.guessed else "_" for c in self.word)

    def render(self) -> str:
        stage = HANGMAN_STAGES[min(self.wrong, self.MAX_WRONG)]
        wrong_letters = sorted(c for c in self.guessed if c not in self.word)
        wrong_str = ", ".join(wrong_letters) if wrong_letters else "нет"
        return (f"**Виселица** — подсказка: *{self.hint}*\n"
                f"{stage}\n"
                f"Слово: `{self.mask()}`\n"
                f"Ошибки: **{self.wrong}/{self.MAX_WRONG}** ({wrong_str})")

    async def pick(self, interaction: discord.Interaction, ch: str | None) -> None:
        if interaction.user.id != self.author:
            await interaction.response.send_message("Это чужая игра.", ephemeral=True)
            return
        if self.over or not ch or ch in self.guessed:
            await interaction.response.defer()
            return
        self.guessed.add(ch)
        if ch not in self.word:
            self.wrong += 1
        won = set(self.word) <= self.guessed
        lost = self.wrong >= self.MAX_WRONG
        if won or lost:
            self.over = True
            for c in self.children:
                c.disabled = True
        else:
            for i, group in enumerate(self.LETTER_ROWS):
                self.children[i].options = self._options(group)
        await interaction.response.edit_message(content=self.render(), view=self)
        if won:
            total = add_score(interaction.user.id, interaction.user.display_name,
                              "Виселица", 1)
            await interaction.followup.send(
                f"🎉 Слово **{self.word}** угадано! Баллов за виселицу: **{total}**",
                ephemeral=True)
            self.stop()
        elif lost:
            await interaction.followup.send(
                f"💀 Попытки кончились. Было слово **{self.word}**.",
                ephemeral=True)
            self.stop()


# ------------------------------------------------------------------ tic tac toe
class TicView(discord.ui.View):
    LINES = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8),
             (0, 4, 8), (2, 4, 6)]

    def __init__(self, author: int):
        super().__init__(timeout=300)
        self.author = author
        self.board = [""] * 9
        self.over = False
        for i in range(9):
            self.add_item(self._cell(i))

    def winner(self, b: list[str]) -> str | None:
        for a, c, d in self.LINES:
            if b[a] and b[a] == b[c] == b[d]:
                return b[a]
        return None

    def render(self, status: str = "Твой ход!") -> str:
        return f"**Крестики-нолики** — ты ❌, бот ⭕\n{status}"

    def bot_move(self) -> None:
        free = [i for i, v in enumerate(self.board) if not v]
        if not free:
            return
        for mark in ("O", "X"):
            for i in free:
                trial = self.board[:]
                trial[i] = mark
                if self.winner(trial) == mark:
                    self.board[i] = "O"
                    return
        if not self.board[4]:
            self.board[4] = "O"
            return
        self.board[random.choice([i for i in free if i in (0, 2, 6, 8)] or free)] = "O"

    def _cell(self, idx: int) -> discord.ui.Button:
        btn = discord.ui.Button(
            label="·",
            style=discord.ButtonStyle.secondary,
            row=idx // 3,
        )

        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.author:
                await interaction.response.send_message("Это чужая партия.", ephemeral=True)
                return
            if self.over or self.board[idx]:
                await interaction.response.defer()
                return
            self.board[idx] = "X"
            if not self.winner(self.board) and "" in self.board:
                self.bot_move()
            w = self.winner(self.board)
            full = "" not in self.board
            if w or full:
                self.over = True
            for i, child in enumerate(self.children):
                cell = self.board[i]
                child.label = {"X": "❌", "O": "⭕"}.get(cell, "·")
                if cell == "X":
                    child.style = discord.ButtonStyle.success if w == "X" else discord.ButtonStyle.primary
                elif cell == "O":
                    child.style = discord.ButtonStyle.danger
                else:
                    child.style = discord.ButtonStyle.secondary
                child.disabled = bool(cell) or self.over

            if w == "X":
                total = add_score(interaction.user.id, interaction.user.display_name,
                                  "Крестики-нолики", 1)
                status = f"🏆 **Победа!** Всего побед: **{total}**"
            elif w == "O":
                status = "🤖 **Бот победил.** Ещё разок?"
            elif full:
                status = "🤝 **Ничья.**"
            else:
                status = "Твой ход!"

            await interaction.response.edit_message(content=self.render(status), view=self)
            if self.over:
                self.stop()

        btn.callback = cb
        return btn


# ------------------------------------------------------------------ guess
class GuessModal(discord.ui.Modal):
    def __init__(self, game: "GuessGame"):
        super().__init__(title="Угадай число (1–100)")
        self.game = game
        self.entry = discord.ui.TextInput(label="Твоё число", placeholder="например 42",
                                          min_length=1, max_length=3)
        self.add_item(self.entry)

    async def on_submit(self, interaction: discord.Interaction):
        await self.game.handle(interaction, self.entry.value)


class GuessGame:
    def __init__(self, author: int):
        self.author = author
        self.target = random.randint(1, 100)
        self.tries = 7
        self.over = False
        self.history: list[str] = []
        self._view: discord.ui.View | None = None
        self._btn: discord.ui.Button | None = None

    def render(self) -> str:
        hist = "\n".join(self.history[-7:])
        base = f"🔢 Я загадал число от **1** до **100**. Осталось попыток: **{self.tries}**."
        return f"{base}\n\n{hist}" if hist else base

    async def handle(self, interaction: discord.Interaction, raw: str):
        if self.over:
            await interaction.response.send_message("Игра уже закончена.", ephemeral=True)
            return
        try:
            guess = int(str(raw).strip())
        except ValueError:
            await interaction.response.send_message("Нужно целое число от 1 до 100.",
                                                    ephemeral=True)
            return
        if not 1 <= guess <= 100:
            await interaction.response.send_message("Только от 1 до 100.", ephemeral=True)
            return
        self.tries -= 1
        if guess == self.target:
            self.over = True
            total = add_score(interaction.user.id, interaction.user.display_name,
                              "Угадай число", 1)
            self.history.append(f"• **{guess}** — 🎉 угадано!")
            if self._btn:
                self._btn.disabled = True
            if self._view:
                self._view.stop()
            await interaction.response.edit_message(
                content=f"🎉 Точно! Это было **{self.target}** (попыток осталось: {self.tries}). Всего побед: **{total}**\n\n" + "\n".join(self.history),
                view=self._view,
            )
        elif self.tries <= 0:
            self.over = True
            self.history.append(f"• **{guess}** — мимо")
            if self._btn:
                self._btn.disabled = True
            if self._view:
                self._view.stop()
            await interaction.response.edit_message(
                content=f"💥 Попытки кончились. Было число **{self.target}**.\n\n" + "\n".join(self.history),
                view=self._view,
            )
        else:
            hint = "📉 меньше" if guess > self.target else "📈 больше"
            self.history.append(f"• **{guess}** → моё число {hint}")
            await interaction.response.edit_message(
                content=self.render(),
                view=self._view,
            )

    def view(self) -> discord.ui.View:
        v = discord.ui.View(timeout=300)
        btn = discord.ui.Button(label="Ввести число", style=discord.ButtonStyle.primary)
        self._view = v
        self._btn = btn

        async def reopen(interaction: discord.Interaction):
            if interaction.user.id != self.author:
                await interaction.response.send_message("Это чужая игра.", ephemeral=True)
                return
            if self.over:
                await interaction.response.send_message("Игра уже закончена.", ephemeral=True)
                return
            await interaction.response.send_modal(GuessModal(self))

        btn.callback = reopen
        v.add_item(btn)
        return v


class BlitzView(discord.ui.View):
    """Fast math blitz: answer within 12 seconds to earn +1 point."""

    def __init__(self, author: int):
        super().__init__(timeout=12)
        self.author = author
        self.answered = False
        op = random.choice(["+", "-", "×"])
        if op == "+":
            a, b = random.randint(12, 85), random.randint(12, 85)
            ans = a + b
        elif op == "-":
            a = random.randint(35, 99)
            b = random.randint(11, a - 5)
            ans = a - b
        else:
            a, b = random.randint(4, 15), random.randint(4, 15)
            ans = a * b
        self.question = f"{a} {op} {b} = ?"
        self.answer = ans

        wrongs: set[int] = set()
        while len(wrongs) < 3:
            delta = random.choice([-12, -10, -4, -2, -1, 1, 2, 4, 10, 12])
            cand = ans + delta
            if cand > 0 and cand != ans:
                wrongs.add(cand)
        opts = [ans] + list(wrongs)
        random.shuffle(opts)
        for val in opts:
            self.add_item(self._make_btn(val))

    def _make_btn(self, val: int) -> discord.ui.Button:
        btn = discord.ui.Button(label=str(val), style=discord.ButtonStyle.primary)

        async def cb(interaction: discord.Interaction):
            if interaction.user.id != self.author:
                await interaction.response.send_message("Это чужой раунд.", ephemeral=True)
                return
            if self.answered:
                await interaction.response.defer()
                return
            self.answered = True
            ok = val == self.answer
            for child in self.children:
                child.disabled = True
                cval = int(child.label)
                if cval == self.answer:
                    child.style = discord.ButtonStyle.success
                elif child is btn and not ok:
                    child.style = discord.ButtonStyle.danger
                else:
                    child.style = discord.ButtonStyle.secondary
            self.stop()
            if ok:
                total = add_score(interaction.user.id, interaction.user.display_name, "Блиц", 1)
                text = f"⚡ **Верно!** `{self.question}` → **{self.answer}**\nБаллов за блиц: **{total}**"
            else:
                text = f"❌ **Мимо!** `{self.question}` → правильный ответ **{self.answer}**."
            await interaction.response.edit_message(content=text, view=self)

        btn.callback = cb
        return btn


def play_slots_text(user_id: int, display_name: str) -> str:
    reels = ["🍒", "🍋", "🍇", "💎", "7️⃣", "🌙"]
    weights = [30, 26, 22, 10, 6, 6]
    roll = random.choices(reels, weights=weights, k=3)
    line = f"[ {roll[0]} | {roll[1]} | {roll[2]} ]"
    if roll[0] == roll[1] == roll[2]:
        pts = 3 if roll[0] in ("7️⃣", "🌙", "💎") else 2
        total = add_score(user_id, display_name, "Слоты", pts)
        return f"🎰 **{line}**\n🔥 **ДЖЕКПОТ!** +{pts} б. (Всего за слоты: **{total}**)"
    if len(set(roll)) == 2:
        total = add_score(user_id, display_name, "Слоты", 1)
        return f"🎰 **{line}**\n✨ **Совпадение!** +1 б. (Всего за слоты: **{total}**)"
    return f"🎰 **{line}**\n💨 Повезёт в следующий раз!"


class GameLauncherView(discord.ui.View):
    """Persistent buttons for launching mini-games without typing slash commands."""

    def __init__(self) -> None:
        super().__init__(timeout=None)

    @discord.ui.button(label="Играть в Викторину", emoji="🎯", style=discord.ButtonStyle.primary, custom_id="game:trivia", row=0)
    async def play_trivia(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        q, opts, correct = random.choice(TRIVIA)
        await interaction.response.send_message(
            f"🎯 **{q}**",
            view=TriviaView(q, opts, correct, interaction.user.id),
            ephemeral=True,
        )

    @discord.ui.button(label="Угадать число", emoji="🔢", style=discord.ButtonStyle.primary, custom_id="game:guess", row=0)
    async def play_guess(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        game = GuessGame(interaction.user.id)
        await interaction.response.send_message(
            "🔢 Я загадал число от **1** до **100**. У тебя **7** попыток.",
            view=game.view(),
            ephemeral=True,
        )

    @discord.ui.button(label="Играть в Виселицу", emoji="🔤", style=discord.ButtonStyle.primary, custom_id="game:hangman", row=0)
    async def play_hangman(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        word, hint = random.choice(HANGMAN_WORDS)
        view = HangmanView(word, hint, interaction.user.id)
        await interaction.response.send_message(view.render(), view=view, ephemeral=True)

    @discord.ui.button(label="Крестики-нолики", emoji="⭕", style=discord.ButtonStyle.primary, custom_id="game:tic", row=1)
    async def play_tic(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        view = TicView(interaction.user.id)
        await interaction.response.send_message(view.render(), view=view, ephemeral=True)

    @discord.ui.button(label="Монетка", emoji="🪙", style=discord.ButtonStyle.secondary, custom_id="game:coin", row=1)
    async def play_coin(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_message(
            "🪙 **" + random.choice(["Орёл", "Решка"]) + "**",
            ephemeral=True,
        )

    @discord.ui.button(label="Кубик", emoji="🎲", style=discord.ButtonStyle.secondary, custom_id="game:dice", row=1)
    async def play_dice(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        await interaction.response.send_message(
            f"🎲 Выпало: **{random.randint(1, 6)}**",
            ephemeral=True,
        )

    @discord.ui.button(label="Играть в КНБ", emoji="🪨", style=discord.ButtonStyle.success, custom_id="game:rps", row=1)
    async def play_rps(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        choices = [("🪨", "Камень"), ("✂️", "Ножницы"), ("📄", "Бумага")]
        beats = {"Камень": "Ножницы", "Ножницы": "Бумага", "Бумага": "Камень"}
        v = discord.ui.View(timeout=900)

        def make_btn(emoji: str, name: str) -> discord.ui.Button:
            btn = discord.ui.Button(label=name, emoji=emoji, style=discord.ButtonStyle.primary)

            async def cb(inter: discord.Interaction):
                if inter.user.id != interaction.user.id:
                    await inter.response.send_message("Это чужая игра.", ephemeral=True)
                    return
                bot_emoji, bot_name = random.choice(choices)
                for c in v.children:
                    c.disabled = True
                if name == bot_name:
                    res = f"🤝 Ничья! Оба выбрали {emoji} **{name}**."
                elif beats[name] == bot_name:
                    total = add_score(inter.user.id, inter.user.display_name, "КНБ", 1)
                    res = f"🏆 Победа! {emoji} **{name}** бьёт {bot_emoji} **{bot_name}**. Баллов: **{total}**"
                else:
                    res = f"🤖 Бот победил! {bot_emoji} **{bot_name}** бьёт {emoji} **{name}**."
                v.stop()
                await inter.response.edit_message(content=res, view=v)

            btn.callback = cb
            return btn

        for em, nm in choices:
            v.add_item(make_btn(em, nm))
        await interaction.response.send_message(
            "🪨✂️📄 **Камень, ножницы, бумага** — выбери свой ход:",
            view=v,
            ephemeral=True,
        )

    @discord.ui.button(label="Быстрый счёт", emoji="⚡", style=discord.ButtonStyle.primary, custom_id="game:blitz", row=2)
    async def play_blitz(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        v = BlitzView(interaction.user.id)
        await interaction.response.send_message(
            f"⚡ **Быстрый счёт** (12 сек): `{v.question}`",
            view=v,
            ephemeral=True,
        )

    @discord.ui.button(label="Крутить слоты", emoji="🎰", style=discord.ButtonStyle.secondary, custom_id="game:slots", row=2)
    async def play_slots(self, interaction: discord.Interaction, button: discord.ui.Button) -> None:
        text = play_slots_text(interaction.user.id, interaction.user.display_name)
        await interaction.response.send_message(text, ephemeral=True)


# ------------------------------------------------------------------ bot
def build_client(gid: int | None) -> discord.Client:
    intents = discord.Intents(guilds=True, voice_states=True, members=True)
    client = discord.Client(intents=intents)
    tree = app_commands.CommandTree(client)
    attach_voice_handlers(client, tree, gid)
    attach_community_handlers(client, gid)
    attach_staff_handlers(client, gid)
    attach_stats_handlers(client, tree, gid)
    attach_moderation_handlers(client, tree, gid)
    attach_ranking_handlers(client, tree, gid)

    async def leaderboard_loop():
        """Refresh the records channel when scores change (throttled)."""
        while True:
            await asyncio.sleep(20)
            if not DIRTY["v"]:
                continue
            DIRTY["v"] = False
            try:
                guild = client.get_guild(gid) if gid else (client.guilds or [None])[0]
                if guild is None:
                    continue
                ch = discord.utils.get(guild.text_channels, name=RECORDS_NAME)
                if ch is None:
                    continue
                try:
                    state = json.loads(LB_STATE.read_text(encoding="utf-8"))
                except Exception:
                    state = {}
                embed = leaderboard_embed()
                lb_view = DailyBonusView()
                if state.get("channel") == str(ch.id) and state.get("id"):
                    try:
                        msg = await ch.fetch_message(int(state["id"]))
                        await msg.edit(embed=embed, view=lb_view)
                        continue
                    except discord.NotFound:
                        pass
                msg = await ch.send(embed=embed, view=lb_view)
                LB_STATE.parent.mkdir(parents=True, exist_ok=True)
                LB_STATE.write_text(json.dumps({"channel": str(ch.id), "id": str(msg.id)}),
                                    encoding="utf-8")
            except Exception as exc:
                print(f"leaderboard refresh failed: {type(exc).__name__}: {exc}")

    async def ensure_registered(local: list[str]) -> None:
        """Check guild + global commands over REST without hitting daily PUT limits."""
        async with REST(load_token()) as rest:
            app = await rest.get("/applications/@me")
            aid = app["id"]
            have: set[str] = set()
            if gid:
                guild_cmds = await rest.get(f"/applications/{aid}/guilds/{gid}/commands")
                have.update(c["name"] for c in guild_cmds)
            global_cmds = await rest.get(f"/applications/{aid}/commands")
            have.update(c["name"] for c in global_cmds)
            missing = [n for n in local if n not in have]
            if not missing:
                print(f"commands registered: {sorted(have)}", flush=True)
                return
            path = f"/applications/{aid}/commands"
            payload = [c.to_dict(tree) for c in tree.get_commands()]
            try:
                res = await rest.request("PUT", path, payload)
                print(f"REST registered {len(res)} global commands: "
                      f"{[c['name'] for c in res]}", flush=True)
            except Exception as exc:
                print(f"REST registration failed: {type(exc).__name__}: {exc}", flush=True)

    @client.event
    async def on_ready():
        print(f"Logged in as {client.user} (id={client.user.id})", flush=True)
        try:
            # Register all persistent views inside on_ready (needs active event loop)
            client.add_view(RolesPanel())
            client.add_view(GameLauncherView())
            client.add_view(DailyBonusView())
            await client.change_presence(
                status=discord.Status.online,
                activity=discord.CustomActivity(name="🌙 LUNARY | RU · /помощь"),
            )
            await client._ensure_voice_trigger()
            await client._ensure_lfg_panel()
            await client._ensure_staff_panel()
            print("persistent views:", list(client._connection._view_store._views.get(None, {}).keys()), flush=True)
            local = [c.name for c in tree.get_commands()]
            print(f"local commands ({len(local)}): {local}", flush=True)
            try:
                await asyncio.wait_for(ensure_registered(local), timeout=15)
            except asyncio.TimeoutError:
                print("ensure_registered timed out — continuing startup", flush=True)
            except Exception as exc:
                print(f"ensure_registered failed: {type(exc).__name__}: {exc}", flush=True)
            DIRTY["v"] = True  # draw the initial leaderboard
            client.loop.create_task(leaderboard_loop())
            client.loop.create_task(stats_loop(client, gid))
        except Exception as exc:
            print(f"startup failed: {type(exc).__name__}: {exc}", flush=True)
        print("READY", flush=True)

    @client.event
    async def on_interaction(interaction: discord.Interaction):
        print(f"INTERACTION: type={interaction.type} data={interaction.data} user={interaction.user.id}", flush=True)

    async def ensure_minigames_forum(interaction: discord.Interaction) -> bool:
        ch = interaction.channel
        in_forum = (
            (isinstance(ch, discord.Thread) and ch.parent_id == MINIGAMES_FORUM_ID)
            or getattr(ch, "id", None) == MINIGAMES_FORUM_ID
        )
        if not in_forum:
            await interaction.response.send_message(
                f"🎮 Мини-игры запускаются на форуме <#{MINIGAMES_FORUM_ID}> — "
                "открой нужную тему и введи команду там!",
                ephemeral=True,
            )
            return False
        return True

    @tree.command(name="sync", description="Обновить слэш-команды бота (только разработчик)")
    async def sync_cmd(interaction: discord.Interaction):
        member = interaction.guild.get_member(interaction.user.id) if interaction.guild else None
        is_dev = bool(
            member
            and (
                member.guild_permissions.administrator
                or any(r.id == 1340630544953638963 for r in member.roles)
            )
        )
        if not is_dev:
            await interaction.response.send_message(
                "Эта команда доступна только разработчику или администратору.",
                ephemeral=True,
            )
            return
        await interaction.response.defer(ephemeral=True)
        try:
            target = discord.Object(id=gid) if gid else None
            synced = await asyncio.wait_for(tree.sync(guild=target), timeout=20)
            names = [c.name for c in synced]
            await interaction.followup.send(
                f"✅ Синхронизировано команд: **{len(names)}**\n`{', '.join(names)}`",
                ephemeral=True,
            )
        except Exception as exc:
            await interaction.followup.send(
                f"⚠️ Ошибка синхронизации: `{type(exc).__name__}: {exc}`",
                ephemeral=True,
            )

    @tree.command(name="помощь", description="Список мини-игр")
    async def help_cmd(interaction: discord.Interaction):
        embed = discord.Embed(
            title="🎮 Мини-игры",
            colour=discord.Colour.gold(),
            description=f"Запускай игры в темах форума <#{MINIGAMES_FORUM_ID}>:",
        )
        embed.add_field(name="`/викторина`", value="вопрос с вариантами", inline=True)
        embed.add_field(name="`/угадай`", value="число от 1 до 100", inline=True)
        embed.add_field(name="`/виселица`", value="слово по буквам", inline=True)
        embed.add_field(name="`/крестики-нолики`", value="против бота", inline=True)
        embed.add_field(name="`/монетка`", value="орёл или решка", inline=True)
        embed.add_field(name="`/кубик`", value="кубик 1–6", inline=True)
        embed.add_field(name="`/блиц`", value="быстрый счёт на 12 сек", inline=True)
        embed.add_field(name="`/слоты`", value="слот-машина на баллы", inline=True)
        embed.add_field(name="`/ежедневно`", value="ежедневный бонус", inline=True)
        embed.add_field(name="`/рекорды`", value="таблица лидеров", inline=True)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @tree.command(name="викторина", description="Вопрос с четырьмя вариантами")
    async def quiz(interaction: discord.Interaction):
        if not await ensure_minigames_forum(interaction):
            return
        q, opts, correct = random.choice(TRIVIA)
        await interaction.response.send_message(
            f"🎯 **{q}**",
            view=TriviaView(q, opts, correct, interaction.user.id),
            ephemeral=True)

    @tree.command(name="угадай", description="Угадай число от 1 до 100")
    async def guess(interaction: discord.Interaction):
        if not await ensure_minigames_forum(interaction):
            return
        game = GuessGame(interaction.user.id)
        await interaction.response.send_message(
            "🔢 Я загадал число от **1** до **100**. У тебя **7** попыток.",
            view=game.view(),
            ephemeral=True)

    @tree.command(name="виселица", description="Угадай слово по буквам")
    async def hangman(interaction: discord.Interaction):
        if not await ensure_minigames_forum(interaction):
            return
        word, hint = random.choice(HANGMAN_WORDS)
        view = HangmanView(word, hint, interaction.user.id)
        await interaction.response.send_message(view.render(), view=view, ephemeral=True)

    @tree.command(name="крестики-нолики", description="Крестики-нолики против бота")
    async def tic(interaction: discord.Interaction):
        if not await ensure_minigames_forum(interaction):
            return
        view = TicView(interaction.user.id)
        await interaction.response.send_message(view.render(), view=view, ephemeral=True)

    @tree.command(name="монетка", description="Орёл или решка")
    async def coin(interaction: discord.Interaction):
        if not await ensure_minigames_forum(interaction):
            return
        await interaction.response.send_message(
            "🪙 **" + random.choice(["Орёл", "Решка"]) + "**",
            ephemeral=True)

    @tree.command(name="кубик", description="Бросить кубик")
    async def dice(interaction: discord.Interaction):
        if not await ensure_minigames_forum(interaction):
            return
        await interaction.response.send_message(
            f"🎲 Выпало: **{random.randint(1, 6)}**",
            ephemeral=True)

    @tree.command(name="блиц", description="Быстрый счёт за 12 секунд")
    async def blitz_cmd(interaction: discord.Interaction):
        if not await ensure_minigames_forum(interaction):
            return
        v = BlitzView(interaction.user.id)
        await interaction.response.send_message(
            f"⚡ **Быстрый счёт** (12 сек): `{v.question}`",
            view=v,
            ephemeral=True,
        )

    @tree.command(name="слоты", description="Слот-машина на баллы")
    async def slots_cmd(interaction: discord.Interaction):
        if not await ensure_minigames_forum(interaction):
            return
        text = play_slots_text(interaction.user.id, interaction.user.display_name)
        await interaction.response.send_message(text, ephemeral=True)

    @tree.command(name="рекорды", description="Таблица лидеров мини-игр")
    async def records(interaction: discord.Interaction):
        await interaction.response.send_message(embed=leaderboard_embed(), ephemeral=True)

    @tree.command(name="ежедневно", description="Забрать ежедневный бонус (раз в 24 часа)")
    async def daily_cmd(interaction: discord.Interaction):
        msg = claim_daily_bonus(interaction.user.id, interaction.user.display_name)
        await interaction.response.send_message(msg, ephemeral=True)

    @tree.command(name="профиль", description="Твоя статистика в мини-играх")
    async def profile_cmd(interaction: discord.Interaction):
        data = _load_scores()
        uid = str(interaction.user.id)
        rec = data.get(uid)
        ranked = sorted(
            data.items(),
            key=lambda kv: sum(kv[1].get("games", {}).values()),
            reverse=True,
        )
        rank = next((i + 1 for i, (k, _) in enumerate(ranked) if k == uid), None)
        embed = discord.Embed(
            title=f"🏅 Профиль: {interaction.user.display_name}",
            colour=discord.Colour.blurple(),
        )
        embed.set_thumbnail(url=interaction.user.display_avatar.url)
        if not rec or not rec.get("games"):
            embed.description = (
                f"У тебя пока нет побед.\nЗагляни на форум <#{MINIGAMES_FORUM_ID}> и сыграй первую игру!"
            )
        else:
            games_map = rec["games"]
            total = sum(games_map.values())
            lines = [f"• **{g}**: {p}" for g, p in sorted(games_map.items(), key=lambda x: -x[1])]
            embed.add_field(name="Всего баллов", value=f"**{total}**", inline=True)
            embed.add_field(name="Место в топе", value=f"**#{rank}**" if rank else "—", inline=True)
            embed.add_field(name="По играм", value="\n".join(lines), inline=False)
        await interaction.response.send_message(embed=embed, ephemeral=True)

    @tree.command(name="кнб", description="Камень, ножницы, бумага (против бота или игрока)")
    @app_commands.describe(соперник="Укажи игрока для дуэли или оставь пустым для игры с ботом")
    async def rps_cmd(interaction: discord.Interaction, соперник: discord.Member | None = None):
        if not await ensure_minigames_forum(interaction):
            return
        choices = [("🪨", "Камень"), ("✂️", "Ножницы"), ("📄", "Бумага")]
        beats = {"Камень": "Ножницы", "Ножницы": "Бумага", "Бумага": "Камень"}

        if соперник is None or соперник.id == interaction.user.id or соперник.bot:
            v = discord.ui.View(timeout=120)

            def make_solo_btn(emoji: str, name: str) -> discord.ui.Button:
                btn = discord.ui.Button(label=name, emoji=emoji, style=discord.ButtonStyle.primary)

                async def cb(inter: discord.Interaction):
                    if inter.user.id != interaction.user.id:
                        await inter.response.send_message("Это чужая игра.", ephemeral=True)
                        return
                    bot_emoji, bot_name = random.choice(choices)
                    for c in v.children:
                        c.disabled = True
                    if name == bot_name:
                        res = f"🤝 Ничья! Оба выбрали {emoji} **{name}**."
                    elif beats[name] == bot_name:
                        total = add_score(inter.user.id, inter.user.display_name, "КНБ", 1)
                        res = f"🏆 Победа! {emoji} **{name}** бьёт {bot_emoji} **{bot_name}**. Баллов: **{total}**"
                    else:
                        res = f"🤖 Бот победил! {bot_emoji} **{bot_name}** бьёт {emoji} **{name}**."
                    v.stop()
                    await inter.response.edit_message(content=res, view=v)

                btn.callback = cb
                return btn

            for em, nm in choices:
                v.add_item(make_solo_btn(em, nm))
            await interaction.response.send_message(
                "🪨✂️📄 **Камень, ножницы, бумага** — выбери свой ход:",
                view=v,
                ephemeral=True,
            )
            return

        # Duel mode (visible to both players)
        duel_picks: dict[int, tuple[str, str]] = {}
        duel_view = discord.ui.View(timeout=180)
        p1, p2 = interaction.user, соперник

        def make_duel_btn(emoji: str, name: str) -> discord.ui.Button:
            btn = discord.ui.Button(label=name, emoji=emoji, style=discord.ButtonStyle.primary)

            async def cb(inter: discord.Interaction):
                if inter.user.id not in (p1.id, p2.id):
                    await inter.response.send_message("Эта дуэль не для тебя.", ephemeral=True)
                    return
                if inter.user.id in duel_picks:
                    await inter.response.send_message("Ты уже выбрал ход!", ephemeral=True)
                    return
                duel_picks[inter.user.id] = (emoji, name)
                if len(duel_picks) < 2:
                    await inter.response.edit_message(
                        content=(
                            f"⚔️ **Дуэль КНБ:** {p1.mention} vs {p2.mention}\n"
                            f"✅ {inter.user.display_name} сделал(а) выбор. Ждём второго игрока!"
                        ),
                        view=duel_view,
                    )
                    return

                e1, n1 = duel_picks[p1.id]
                e2, n2 = duel_picks[p2.id]
                for c in duel_view.children:
                    c.disabled = True
                duel_view.stop()

                if n1 == n2:
                    outcome = "🤝 **Ничья!**"
                elif beats[n1] == n2:
                    tot = add_score(p1.id, p1.display_name, "КНБ", 1)
                    outcome = f"🏆 Победил(а) {p1.mention}! (Баллов в КНБ: **{tot}**)"
                else:
                    tot = add_score(p2.id, p2.display_name, "КНБ", 1)
                    outcome = f"🏆 Победил(а) {p2.mention}! (Баллов в КНБ: **{tot}**)"

                await inter.response.edit_message(
                    content=(
                        f"⚔️ **Дуэль КНБ:** {p1.mention} vs {p2.mention}\n\n"
                        f"• {p1.display_name}: {e1} **{n1}**\n"
                        f"• {p2.display_name}: {e2} **{n2}**\n\n"
                        f"{outcome}"
                    ),
                    view=duel_view,
                )

            btn.callback = cb
            return btn

        for em, nm in choices:
            duel_view.add_item(make_duel_btn(em, nm))
        await interaction.response.send_message(
            f"⚔️ **Дуэль КНБ:** {p1.mention} вызывает {p2.mention}! Выбирайте ход:",
            view=duel_view,
        )

    return client


if __name__ == "__main__":
    gid = get_guild_id()
    if gid is None:
        print("WARNING: no guild id yet — run 01_discover.py first.")
    build_client(gid).run(load_token(), log_handler=None)
