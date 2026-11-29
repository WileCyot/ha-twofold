"""State manager for Twofold: storage, the daily question, answers, notifications."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime
import logging
import random
import secrets
from typing import Any

from homeassistant.core import CALLBACK_TYPE, Event, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.event import async_track_time_change
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    ACTION_REPLY,
    CONF_ALLOW_SKIP,
    CONF_CATEGORIES,
    CONF_CUSTOM_ENABLED,
    CONF_CUSTOM_MAX_DAYS,
    CONF_CUSTOM_MIN_DAYS,
    CONF_DASHBOARD_PATH,
    CONF_NOTIFY_A,
    CONF_NOTIFY_B,
    CONF_NOTIFY_NEW,
    CONF_NOTIFY_PARTNER,
    CONF_NOTIFY_REPLY,
    CONF_NOTIFY_REVEAL,
    CONF_NOTIFY_SHOW_TEXT,
    CONF_PARTNER_A,
    CONF_PARTNER_B,
    CONF_QUESTION_TIME,
    CONF_REMINDER_ENABLED,
    CONF_REMINDER_TIME,
    DEFAULTS,
    EVENT_REVEALED,
    STORAGE_KEY,
    STORAGE_VERSION,
    TAG_PREFIX,
    VERSION,
)
from .engine import (
    MAX_WAITING,
    clean_answer,
    clean_question,
    day_view,
    is_revealed,
    pick_question,
    release_date,
    streak,
    together,
)
from .questions import QUESTIONS

_LOGGER = logging.getLogger(__name__)

SAVE_DELAY = 5
EARLIER_IN_SNAPSHOT = 10
_STOCK_IDS = {question[0] for question in QUESTIONS}


class TwofoldError(HomeAssistantError):
    """A user-facing Twofold error."""


def _parse_time(value: Any, fallback: tuple[int, int]) -> tuple[int, int]:
    try:
        parts = str(value).split(":")
        return int(parts[0]) % 24, int(parts[1]) % 60
    except (ValueError, IndexError):
        return fallback


class TwofoldManager:
    """Owns all Twofold data."""

    def __init__(self, hass: HomeAssistant, options: dict[str, Any]) -> None:
        self.hass = hass
        self.options: dict[str, Any] = {**DEFAULTS, **options}
        self._store: Store[dict[str, Any]] = Store(hass, STORAGE_VERSION, STORAGE_KEY)
        self.data: dict[str, Any] = {}
        self._listeners: list[Callable[[], None]] = []
        self._unsubs: list[CALLBACK_TYPE] = []
        self._rng = random.SystemRandom()

    # ------------------------------------------------------------------
    # lifecycle
    # ------------------------------------------------------------------
    async def async_load(self) -> None:
        stored = await self._store.async_load() or {}
        self.data = {
            "days": stored.get("days", {}),
            "used": stored.get("used", []),
            "waiting": stored.get("waiting", []),
        }

    @callback
    def async_start(self) -> None:
        hour, minute = self._question_time()
        self._unsubs.append(
            async_track_time_change(self.hass, self._handle_question_time, hour=hour, minute=minute, second=0)
        )
        if self.options.get(CONF_REMINDER_ENABLED):
            hour, minute = _parse_time(self.options.get(CONF_REMINDER_TIME), (20, 0))
            self._unsubs.append(
                async_track_time_change(self.hass, self._handle_reminder, hour=hour, minute=minute, second=0)
            )
        # The streak can change when the day does.
        self._unsubs.append(
            async_track_time_change(self.hass, self._handle_midnight, hour=0, minute=0, second=5)
        )
        self._unsubs.append(
            self.hass.bus.async_listen("mobile_app_notification_action", self._handle_action)
        )
        # Ask the very first question right away, but quietly: installing Twofold
        # should not push a question to anyone's phone. After that, catch up
        # (with the usual notification) if a restart ran past the question time.
        now = dt_util.now()
        if not self.data["days"]:
            self._issue(notify=False)
        elif (now.hour, now.minute) >= self._question_time():
            self._issue()

    @callback
    def async_stop(self) -> None:
        for unsub in self._unsubs:
            unsub()
        self._unsubs.clear()

    async def async_flush(self) -> None:
        await self._store.async_save(self.data)

    @callback
    def async_add_listener(self, listener: Callable[[], None]) -> CALLBACK_TYPE:
        self._listeners.append(listener)

        @callback
        def _remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _remove

    @callback
    def _notify(self) -> None:
        for listener in list(self._listeners):
            try:
                listener()
            except Exception:  # noqa: BLE001 - one bad listener must not break the rest
                _LOGGER.exception("Twofold listener failed")

    @callback
    def _changed(self) -> None:
        self._store.async_delay_save(lambda: self.data, SAVE_DELAY)
        self._notify()

    @callback
    def _save_quietly(self) -> None:
        """Persist without telling anyone, so an added question leaves no trace."""
        self._store.async_delay_save(lambda: self.data, SAVE_DELAY)

    # ------------------------------------------------------------------
    # people
    # ------------------------------------------------------------------
    @property
    def partners(self) -> list[str]:
        first = self.options.get(CONF_PARTNER_A)
        second = self.options.get(CONF_PARTNER_B)
        if not first or not second or first == second:
            return []
        return [first, second]

    def other(self, person: str) -> str:
        first, second = self.partners
        return second if person == first else first

    def person_for_user(self, user_id: str | None) -> str | None:
        if not user_id:
            return None
        for state in self.hass.states.async_all("person"):
            if state.attributes.get("user_id") == user_id:
                return state.entity_id
        return None

    def person_name(self, person: str) -> str:
        state = self.hass.states.get(person)
        if state is None:
            return person.split(".", 1)[-1].replace("_", " ").title()
        return state.name

    def _person(self, person: str) -> dict[str, Any]:
        state = self.hass.states.get(person)
        return {
            "id": person,
            "name": self.person_name(person),
            "picture": state.attributes.get("entity_picture") if state else None,
        }

    # ------------------------------------------------------------------
    # the daily question
    # ------------------------------------------------------------------
    def _question_time(self) -> tuple[int, int]:
        return _parse_time(self.options.get(CONF_QUESTION_TIME), (7, 0))

    def _pool(self) -> list[tuple[str, str, str]]:
        enabled = set(self.options.get(CONF_CATEGORIES) or [])
        return [question for question in QUESTIONS if question[1] in enabled]

    def _today(self) -> str:
        return dt_util.now().date().isoformat()

    def _current(self) -> str | None:
        """The newest question's day, which is today's once it has been asked."""
        days = self.data["days"]
        return max(days) if days else None

    def _take(self, choice: dict[str, Any]) -> dict[str, Any]:
        """Mark a picked question as used and build its day record."""
        record: dict[str, Any] = {
            "qid": choice["qid"],
            "cat": choice["cat"],
            "text": choice["text"],
            "answers": {},
            "skips": 0,
        }
        if choice["added"]:
            waiting: list[dict[str, Any]] = self.data["waiting"]
            for item in waiting:
                if item["id"] == choice["qid"]:
                    waiting.remove(item)
                    if item.get("again"):
                        record["again"] = True
                    break
            return record
        used: list[str] = self.data["used"]
        if choice["reset"]:
            pool_ids = {question[0] for question in self._pool()}
            used[:] = [qid for qid in used if qid not in pool_ids]
        used.append(choice["qid"])
        return record

    @callback
    def _issue(self, notify: bool = True) -> bool:
        """Ask today's question if it has not been asked yet."""
        if len(self.partners) != 2:
            return False
        days: dict[str, dict[str, Any]] = self.data["days"]
        now = dt_util.now()
        today = now.date().isoformat()
        if today in days:
            return False
        last = days[max(days)] if days else {}
        choice = pick_question(
            self._pool(),
            set(self.data["used"]),
            self.data["waiting"],
            now.date(),
            self._rng,
            last_category=last.get("cat", ""),
        )
        if choice is None:
            _LOGGER.warning("Twofold has no question to ask: every category is switched off")
            return False
        days[today] = self._take(choice)
        self._changed()
        if notify:
            self.hass.async_create_task(self._notify_new(today))
        return True

    @callback
    def _handle_question_time(self, _now: datetime) -> None:
        self._issue()

    @callback
    def _handle_midnight(self, _now: datetime) -> None:
        self._notify()

    @callback
    def answer(self, person: str | None, day: str, text: Any, source: str = "card") -> None:
        """Save one partner's answer. Both answers unlock once both are in."""
        partners = self.partners
        if person not in partners:
            raise TwofoldError("Only the two partners can answer")
        record = self.data["days"].get(day)
        if record is None:
            raise TwofoldError("That question no longer exists")
        cleaned = clean_answer(text)
        if not cleaned:
            raise TwofoldError("Write an answer first")
        if is_revealed(record, partners):
            raise TwofoldError("Answers are locked once you have both answered")
        first_time = person not in record["answers"]
        record["answers"][person] = {"text": cleaned, "at": dt_util.utcnow().isoformat()}
        other = self.other(person)
        if is_revealed(record, partners):
            record["revealed"] = dt_util.utcnow().isoformat()
            self.hass.bus.async_fire(EVENT_REVEALED, {"day": day})
            # The one who answered in the card is already looking at both answers.
            told = [other] + ([person] if source == "notification" else [])
            self.hass.async_create_task(self._notify_revealed(day, told))
            if person not in told:
                self.hass.async_create_task(self._clear(person, day))
        else:
            self.hass.async_create_task(self._clear(person, day))
            if first_time:
                self.hass.async_create_task(self._notify_partner(day, person, other))
        self._changed()

    def can_skip(self) -> bool:
        if not self.options.get(CONF_ALLOW_SKIP):
            return False
        record = self.data["days"].get(self._today())
        return bool(record) and not record["answers"] and int(record.get("skips", 0)) < 1

    @callback
    def skip(self, person: str | None) -> None:
        """Swap today's question for another one. Once a day, before anyone answers."""
        if person not in self.partners:
            raise TwofoldError("Only the two partners can do that")
        if not self.options.get(CONF_ALLOW_SKIP):
            raise TwofoldError("Swapping the question is switched off")
        now = dt_util.now()
        today = now.date().isoformat()
        record = self.data["days"].get(today)
        if record is None:
            raise TwofoldError("There is no question to swap today")
        if record["answers"]:
            raise TwofoldError("Someone has already answered this one")
        if int(record.get("skips", 0)) >= 1:
            raise TwofoldError("Today's question has already been swapped once")
        choice = pick_question(
            self._pool(),
            set(self.data["used"]),
            self.data["waiting"],
            now.date(),
            self._rng,
            last_category=record.get("cat", ""),
            avoid=record["qid"],
        )
        if choice is None:
            raise TwofoldError("There is no other question to swap to")
        replacement = self._take(choice)
        replacement["skips"] = 1
        if record["qid"] not in _STOCK_IDS and not record.get("again"):
            # A question one of you wrote gets one more chance on a later day.
            self.data["waiting"].append(
                {
                    "id": record["qid"],
                    "text": record["text"],
                    "release": self._release(now).isoformat(),
                    "again": True,
                }
            )
        self.data["days"][today] = replacement
        self._changed()
        self.hass.async_create_task(self._notify_new(today))

    def _release(self, now: datetime):
        return release_date(
            now.date(),
            self.options.get(CONF_CUSTOM_MIN_DAYS) or 1,
            self.options.get(CONF_CUSTOM_MAX_DAYS) or 1,
            self._rng,
        )

    @callback
    def add_question(self, person: str | None, text: Any) -> None:
        """Put a partner's own question into the mix.

        Who wrote it is deliberately not recorded anywhere, and nobody is told
        that a question was added or when it will come up.
        """
        if not self.options.get(CONF_CUSTOM_ENABLED):
            raise TwofoldError("Adding your own questions is switched off")
        if person not in self.partners:
            raise TwofoldError("Only the two partners can add questions")
        cleaned = clean_question(text)
        if len(cleaned) < 5:
            raise TwofoldError("Write a question first")
        waiting: list[dict[str, Any]] = self.data["waiting"]
        if any(item["text"].casefold() == cleaned.casefold() for item in waiting):
            return
        if len(waiting) >= MAX_WAITING:
            raise TwofoldError("There are plenty of questions waiting already")
        waiting.append(
            {
                "id": "q" + secrets.token_hex(6),
                "text": cleaned,
                "release": self._release(dt_util.now()).isoformat(),
            }
        )
        self._save_quietly()

    # ------------------------------------------------------------------
    # views
    # ------------------------------------------------------------------
    def history(self, person: str, before: str | None = None, limit: int = EARLIER_IN_SNAPSHOT) -> list[dict[str, Any]]:
        """Earlier questions, newest first, as this partner may see them."""
        if person not in self.partners:
            return []
        other = self.other(person)
        days: dict[str, dict[str, Any]] = self.data["days"]
        current = self._current()
        keys = sorted((day for day in days if day != current and (not before or day < before)), reverse=True)
        return [day_view(day, days[day], person, other) for day in keys[: max(1, limit)]]

    def snapshot_for(self, person: str | None) -> dict[str, Any]:
        """Everything the card needs, limited to what this person may see."""
        partners = self.partners
        hour, minute = self._question_time()
        snap: dict[str, Any] = {
            "version": VERSION,
            "configured": len(partners) == 2,
            "partner": person in partners,
            "question_time": f"{hour:02d}:{minute:02d}",
        }
        if not snap["partner"]:
            return snap
        assert person is not None
        other = self.other(person)
        days: dict[str, dict[str, Any]] = self.data["days"]
        current = self._current()
        today = dt_util.now().date()
        snap.update(
            {
                "me": self._person(person),
                "other": self._person(other),
                "current": day_view(current, days[current], person, other) if current else None,
                "is_today": current == today.isoformat(),
                "today": today.isoformat(),
                "streak": streak(days, partners, today),
                "together": together(days, partners),
                "can_skip": self.can_skip(),
                "custom_enabled": bool(self.options.get(CONF_CUSTOM_ENABLED)),
                "earlier": self.history(person),
                "has_more": len(days) - 1 > EARLIER_IN_SNAPSHOT,
            }
        )
        return snap

    def status(self) -> dict[str, Any]:
        """Today's progress without any of the words, safe to show on any dashboard."""
        partners = self.partners
        days: dict[str, dict[str, Any]] = self.data["days"]
        today = dt_util.now().date()
        record = days.get(today.isoformat())
        answered = [p for p in partners if record and p in record["answers"]]
        if record is None or len(partners) != 2:
            state = "no_question"
        elif len(answered) == 2:
            state = "both_answered"
        elif answered:
            state = "one_answered"
        else:
            state = "waiting"
        return {
            "state": state,
            "day": today.isoformat() if record else None,
            "answered_by": [self.person_name(p) for p in answered],
            "streak": streak(days, partners, today),
            "answered_together": together(days, partners),
        }

    # ------------------------------------------------------------------
    # notifications
    # ------------------------------------------------------------------
    def service_for(self, person: str) -> str | None:
        """notify service name (without the domain) for a partner's phone."""
        key = CONF_NOTIFY_A if person == self.options.get(CONF_PARTNER_A) else CONF_NOTIFY_B
        mapped = self.options.get(key)
        if mapped:
            name = str(mapped).split(".", 1)[-1]
            return name if self.hass.services.has_service("notify", name) else None
        state = self.hass.states.get(person)
        if state is None:
            return None
        for tracker in state.attributes.get("device_trackers") or []:
            name = f"mobile_app_{tracker.split('.', 1)[-1]}"
            if self.hass.services.has_service("notify", name):
                return name
        return None

    async def _send(self, person: str, payload: dict[str, Any]) -> bool:
        service = self.service_for(person)
        if service is None:
            return False
        try:
            await self.hass.services.async_call("notify", service, payload, blocking=True)
        except Exception as err:  # noqa: BLE001 - a broken phone must not stop the other one
            _LOGGER.warning("Twofold could not notify via notify.%s: %s", service, err)
            return False
        return True

    def _base_data(self, day: str) -> dict[str, Any]:
        data: dict[str, Any] = {"tag": f"{TAG_PREFIX}{day}", "group": "twofold"}
        path = self.options.get(CONF_DASHBOARD_PATH)
        if path:
            data["url"] = path
            data["clickAction"] = path
        return data

    async def _send_question(self, person: str, day: str, title: str) -> bool:
        record = self.data["days"].get(day)
        if record is None:
            return False
        data = self._base_data(day)
        if self.options.get(CONF_NOTIFY_SHOW_TEXT):
            message = record["text"]
            if self.options.get(CONF_NOTIFY_REPLY):
                data["action_data"] = {"twofold_day": day}
                data["actions"] = [
                    {
                        "action": ACTION_REPLY,
                        "title": "Answer",
                        "behavior": "textInput",
                        "textInputButtonTitle": "Send",
                        "textInputPlaceholder": "Your answer",
                    }
                ]
        else:
            message = "A question is waiting for the two of you."
        return await self._send(person, {"title": title, "message": message, "data": data})

    async def _notify_new(self, day: str) -> None:
        if not self.options.get(CONF_NOTIFY_NEW):
            return
        for person in self.partners:
            await self._send_question(person, day, "Today's question")

    async def _notify_partner(self, day: str, who: str, to: str) -> None:
        if not self.options.get(CONF_NOTIFY_PARTNER):
            return
        await self._send_question(to, day, f"{self.person_name(who)} has answered. Your turn")

    async def _notify_revealed(self, day: str, people: list[str]) -> None:
        if not self.options.get(CONF_NOTIFY_REVEAL):
            for person in people:
                await self._clear(person, day)
            return
        for person in people:
            await self._send(
                person,
                {
                    "title": "You have both answered",
                    "message": f"Open Twofold to see what {self.person_name(self.other(person))} said.",
                    "data": self._base_data(day),
                },
            )

    async def async_send_test(self, person: str | None) -> None:
        """Send one partner the current question's notification, exactly as the daily one."""
        if person not in self.partners:
            raise TwofoldError("Choose one of the two partners")
        day = self._current()
        if day is None:
            raise TwofoldError("There is no question yet")
        if self.service_for(person) is None:
            raise TwofoldError(
                f"No phone found for {self.person_name(person)}. "
                "Choose one under Configure, Partners and phones."
            )
        if not await self._send_question(person, day, "Today's question"):
            raise TwofoldError(f"The notification to {self.person_name(person)} failed")

    async def _clear(self, person: str, day: str) -> None:
        await self._send(person, {"message": "clear_notification", "data": {"tag": f"{TAG_PREFIX}{day}"}})

    async def _handle_reminder(self, _now: datetime) -> None:
        await self.async_send_reminders()

    async def async_send_reminders(self) -> int:
        """Nudge whoever has not answered today's question. Returns how many were sent."""
        partners = self.partners
        day = self._today()
        record = self.data["days"].get(day)
        if record is None or len(partners) != 2:
            return 0
        sent = 0
        for person in partners:
            if person in record["answers"]:
                continue
            other = self.other(person)
            title = (
                f"{self.person_name(other)} is waiting on your answer"
                if other in record["answers"]
                else "Today's question is still open"
            )
            if await self._send_question(person, day, title):
                sent += 1
        return sent

    @callback
    def _handle_action(self, event: Event) -> None:
        """A partner typed an answer straight into the notification."""
        data = event.data
        if data.get("action") != ACTION_REPLY:
            return
        extra = data.get("action_data")
        day = extra.get("twofold_day") if isinstance(extra, dict) else None
        if not day:
            tag = str(data.get("tag") or "")
            day = tag[len(TAG_PREFIX) :] if tag.startswith(TAG_PREFIX) else None
        if not day or day not in self.data["days"]:
            return
        person = self.person_for_user(event.context.user_id)
        if person is None:
            _LOGGER.warning("Twofold got a reply from a phone it could not match to a person")
            return
        try:
            self.answer(person, day, data.get("reply_text"), source="notification")
        except TwofoldError as err:
            _LOGGER.debug("Ignoring a notification reply: %s", err)
