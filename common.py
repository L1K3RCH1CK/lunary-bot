"""Shared helpers: token, report paths, and a small raw Discord REST client.

The REST client is used for AutoMod and message posting because discord.py's
version-dependent wrappers are not worth the risk; the gateway bot (games)
uses discord.py instead.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

import aiohttp

HERE = Path(__file__).resolve().parent
OUT = HERE / "report"
TOKEN_FILE = HERE / "token.txt"
GUILD_FILE = OUT / "guild_id.txt"
LIBS = HERE / "libs"
API = "https://discord.com/api/v10"

if str(LIBS) not in sys.path:
    sys.path.insert(0, str(LIBS))


def load_token() -> str:
    tok = os.environ.get("DISCORD_BOT_TOKEN", "").strip()
    if not tok and TOKEN_FILE.exists():
        tok = TOKEN_FILE.read_text(encoding="utf-8-sig").strip()
    if not tok:
        sys.exit(f"No token found. Put it in {TOKEN_FILE} or set DISCORD_BOT_TOKEN.")
    tok = tok.removeprefix("Authorization:").strip()
    if tok.lower().startswith("bot "):
        tok = tok[4:].strip()
    tok = tok.strip('"').strip("'")
    if "." not in tok or len(tok) < 50:
        sys.exit("That token doesn't look like a Discord bot token.")
    return tok


def write_json(name: str, data) -> Path:
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / name
    p.write_text(json.dumps(data, indent=2, ensure_ascii=False, default=str),
                 encoding="utf-8")
    return p


def read_json(name: str):
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def set_guild_id(gid: int) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    GUILD_FILE.write_text(str(gid), encoding="utf-8")


def get_guild_id() -> int | None:
    if GUILD_FILE.exists():
        raw = GUILD_FILE.read_text(encoding="utf-8").strip()
        if raw.isdigit():
            return int(raw)
    return None


class REST:
    """Minimal async Discord REST client with 429 handling."""

    def __init__(self, token: str):
        self.token = token
        self.session: aiohttp.ClientSession | None = None

    async def __aenter__(self):
        self.session = aiohttp.ClientSession(headers={
            "Authorization": f"Bot {self.token}",
            "User-Agent": "DiscordBot (https://github.com/lunary-toolkit, 1.0)",
            "X-RateLimit-Precision": "millisecond",
        })
        return self

    async def __aexit__(self, *exc):
        if self.session:
            await self.session.close()

    async def request(self, method: str, path: str, payload=None, tries: int = 5):
        assert self.session is not None, "use 'async with REST(...)'"
        url = API + path
        last = ""
        for _ in range(tries):
            async with self.session.request(method, url, json=payload) as r:
                if r.status == 429:
                    data = await r.json()
                    await asyncio.sleep(float(data.get("retry_after", 1)) + 0.25)
                    last = "429 rate limited"
                    continue
                body = await r.text()
                if r.status == 204:
                    return None
                if r.status >= 400:
                    raise RuntimeError(f"{method} {path} -> {r.status}: {body[:500]}")
                return json.loads(body) if body else None
        raise RuntimeError(f"{method} {path}: gave up after {tries} tries ({last})")

    async def get(self, path: str):
        return await self.request("GET", path)

    async def post(self, path: str, payload=None):
        return await self.request("POST", path, payload)

    async def patch(self, path: str, payload=None):
        return await self.request("PATCH", path, payload)

    async def delete(self, path: str):
        return await self.request("DELETE", path)


# ---- permission bit helpers ------------------------------------------------
ADMINISTRATOR = 1 << 3
VIEW_CHANNEL = 1 << 10
SEND_MESSAGES = 1 << 11
MANAGE_MESSAGES = 1 << 13
KICK_MEMBERS = 1 << 1
BAN_MEMBERS = 1 << 2
MANAGE_CHANNELS = 1 << 4
MANAGE_GUILD = 1 << 5
MODERATE_MEMBERS = 1 << 40


def is_staff_role(role: dict) -> bool:
    perms = int(role.get("permissions", 0))
    mask = ADMINISTRATOR | MANAGE_GUILD | MANAGE_MESSAGES | KICK_MEMBERS | \
        BAN_MEMBERS | MODERATE_MEMBERS | MANAGE_CHANNELS
    return bool(perms & mask)
