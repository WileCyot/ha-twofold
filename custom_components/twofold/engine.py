"""Pure logic for Twofold.

Nothing in here imports Home Assistant or the rest of the package, so the
tests can load this file on its own.
"""

from __future__ import annotations

from datetime import date, timedelta
import random
from typing import Any

MAX_QUESTION = 300
MAX_ANSWER = 2000
MAX_WAITING = 200  # questions people have added that have not come up yet


def clean_question(value: Any) -> str:
    """One tidy line."""
    return " ".join(str(value or "").split())[:MAX_QUESTION].strip()


def clean_answer(value: Any) -> str:
    """Keep line breaks, drop the padding."""
    return str(value or "").strip()[:MAX_ANSWER].strip()


def release_date(today: date, shortest: int, longest: int, rng: random.Random) -> date:
    """The day an added question becomes eligible: a random wait, never zero."""
    low, high = sorted((max(1, int(shortest)), max(1, int(longest))))
    return today + timedelta(days=rng.randint(low, high))


def pick_question(
    pool: list[tuple[str, str, str]],
    used: set[str],
    waiting: list[dict[str, Any]],
    today: date,
    rng: random.Random,
    last_category: str = "",
    avoid: str = "",
) -> dict[str, Any] | None:
    """Choose the question for ``today``.

    ``pool`` is the built-in library already narrowed to the switched-on
    categories, ``used`` the built-in ids already asked, ``waiting`` the
    questions people added. A waiting question whose day has come goes first.

    Returns ``{"qid", "cat", "text", "added", "reset"}`` or None when there is
    nothing to ask. ``added`` says the question came from ``waiting``;
    ``reset`` says the built-in library ran out and starts over.
    """
    iso = today.isoformat()
    ready = sorted(
        (item for item in waiting if item["release"] <= iso and item["id"] != avoid),
        key=lambda item: (item["release"], item["id"]),
    )
    if ready:
        item = ready[0]
        return {"qid": item["id"], "cat": "", "text": item["text"], "added": True, "reset": False}

    candidates = [q for q in pool if q[0] != avoid]
    if not candidates:
        return None
    fresh = [q for q in candidates if q[0] not in used]
    reset = not fresh
    if reset:
        fresh = candidates
    varied = [q for q in fresh if q[1] != last_category] or fresh
    qid, category, text = rng.choice(varied)
    return {"qid": qid, "cat": category, "text": text, "added": False, "reset": reset}


def is_revealed(record: dict[str, Any] | None, partners: list[str]) -> bool:
    """Answers unlock only when both partners have answered."""
    if not record or len(partners) != 2:
        return False
    answers = record.get("answers") or {}
    return all(partner in answers for partner in partners)


def day_view(day: str, record: dict[str, Any], me: str, other: str) -> dict[str, Any]:
    """What one partner is allowed to see of a day's question."""
    answers = record.get("answers") or {}
    mine = answers.get(me)
    theirs = answers.get(other)
    revealed = mine is not None and theirs is not None
    return {
        "day": day,
        "question": record["text"],
        "mine": mine["text"] if mine else None,
        "mine_at": mine["at"] if mine else None,
        "partner_answered": theirs is not None,
        "revealed": revealed,
        "theirs": theirs["text"] if revealed else None,
        "theirs_at": theirs["at"] if revealed else None,
    }


def streak(days: dict[str, dict[str, Any]], partners: list[str], today: date) -> int:
    """Days in a row that both answered. Today still being open does not break it."""
    cursor = today
    if not is_revealed(days.get(cursor.isoformat()), partners):
        cursor -= timedelta(days=1)
    count = 0
    while is_revealed(days.get(cursor.isoformat()), partners):
        count += 1
        cursor -= timedelta(days=1)
    return count


def together(days: dict[str, dict[str, Any]], partners: list[str]) -> int:
    """How many questions both have answered."""
    return sum(1 for record in days.values() if is_revealed(record, partners))
