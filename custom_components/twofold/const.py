"""Constants for Twofold."""

from __future__ import annotations

from .questions import DEFAULT_CATEGORIES

DOMAIN = "twofold"
VERSION = "0.1.0"

STORAGE_KEY = DOMAIN
STORAGE_VERSION = 1

URL_BASE = "/twofold_static"
CARD_FILENAME = "twofold-card.js"

EVENT_REVEALED = "twofold_revealed"

CONF_PARTNER_A = "partner_a"
CONF_PARTNER_B = "partner_b"
CONF_NOTIFY_A = "notify_a"
CONF_NOTIFY_B = "notify_b"

CONF_QUESTION_TIME = "question_time"
CONF_CATEGORIES = "categories"
CONF_CUSTOM_ENABLED = "custom_enabled"
CONF_CUSTOM_MIN_DAYS = "custom_min_days"
CONF_CUSTOM_MAX_DAYS = "custom_max_days"
CONF_ALLOW_SKIP = "allow_skip"

CONF_NOTIFY_NEW = "notify_new"
CONF_NOTIFY_SHOW_TEXT = "notify_show_text"
CONF_NOTIFY_REPLY = "notify_reply"
CONF_NOTIFY_PARTNER = "notify_partner"
CONF_NOTIFY_REVEAL = "notify_reveal"
CONF_REMINDER_ENABLED = "reminder_enabled"
CONF_REMINDER_TIME = "reminder_time"
CONF_DASHBOARD_PATH = "dashboard_path"

DEFAULTS: dict = {
    CONF_NOTIFY_A: "",
    CONF_NOTIFY_B: "",
    CONF_QUESTION_TIME: "07:00:00",
    CONF_CATEGORIES: list(DEFAULT_CATEGORIES),
    CONF_CUSTOM_ENABLED: True,
    CONF_CUSTOM_MIN_DAYS: 3,
    CONF_CUSTOM_MAX_DAYS: 21,
    CONF_ALLOW_SKIP: True,
    CONF_NOTIFY_NEW: True,
    CONF_NOTIFY_SHOW_TEXT: True,
    CONF_NOTIFY_REPLY: True,
    CONF_NOTIFY_PARTNER: True,
    CONF_NOTIFY_REVEAL: True,
    CONF_REMINDER_ENABLED: True,
    CONF_REMINDER_TIME: "20:00:00",
    CONF_DASHBOARD_PATH: "",
}

# The phone apps send this action name back for a typed reply.
ACTION_REPLY = "REPLY"
TAG_PREFIX = "twofold_"
