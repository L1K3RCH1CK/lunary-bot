"""Unified entry point for hosting (runs games + roles panel + custom voices)."""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


def _load_env(path: Path) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, val = line.split("=", 1)
        os.environ.setdefault(key.strip(), val.strip())


_load_env(BASE_DIR / ".env")
if os.environ.get("DISCORD_TOKEN") and not os.environ.get("DISCORD_BOT_TOKEN"):
    os.environ["DISCORD_BOT_TOKEN"] = os.environ["DISCORD_TOKEN"]

from common import get_guild_id, load_token  # noqa: E402
from games_bot import build_client  # noqa: E402

if __name__ == "__main__":
    import discord
    discord.utils.setup_logging()
    gid = get_guild_id()
    build_client(gid).run(load_token(), log_handler=None)
