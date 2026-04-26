"""Environment loading for Project Y.

Loads two .env files in order so secrets stay in the coord repo:
  1. ./.env                — local repo (PORTFOLIO_COORD_ROOT)
  2. <COORD_ROOT>/.env     — shared (OPENROUTER_API_KEY, SEC_USER_AGENT, ...)
Existing env vars are not overridden, matching dotenv default semantics.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv


REPO_ROOT = Path(__file__).resolve().parents[2]


def load_env() -> dict[str, str | None]:
    load_dotenv(REPO_ROOT / ".env")
    coord = os.environ.get("PORTFOLIO_COORD_ROOT")
    if coord:
        load_dotenv(Path(coord) / ".env")
    return {
        "PORTFOLIO_COORD_ROOT": os.environ.get("PORTFOLIO_COORD_ROOT"),
        "OPENROUTER_API_KEY_set": "yes" if os.environ.get("OPENROUTER_API_KEY") else "no",
        "SEC_USER_AGENT_set": "yes" if os.environ.get("SEC_USER_AGENT") else "no",
    }
