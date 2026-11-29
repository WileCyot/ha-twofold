"""WebSocket API used by the Twofold card.

No command takes a person: who is asking always comes from the signed-in
user, so one partner can never read or write as the other.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol

from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN
from .manager import TwofoldError, TwofoldManager


def _manager(hass: HomeAssistant) -> TwofoldManager | None:
    return hass.data.get(DOMAIN, {}).get("manager")


_HANDLED = object()


def _with_manager(func):
    """Resolve the manager and the asking person; turn Twofold errors into websocket errors."""

    @callback
    def wrapper(
        hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
    ) -> None:
        manager = _manager(hass)
        if manager is None:
            connection.send_error(msg["id"], "not_loaded", "Twofold is not set up")
            return
        person = manager.person_for_user(connection.user.id if connection.user else None)
        try:
            result = func(hass, connection, msg, manager, person)
        except TwofoldError as err:
            connection.send_error(msg["id"], "twofold_error", str(err))
            return
        if result is not _HANDLED:
            connection.send_result(msg["id"], result)

    return wrapper


@websocket_api.websocket_command({vol.Required("type"): "twofold/subscribe"})
@_with_manager
def ws_subscribe(hass, connection, msg, manager, person):
    user_id = connection.user.id if connection.user else None

    @callback
    def forward() -> None:
        current = _manager(hass)
        if current is not None:
            connection.send_message(
                websocket_api.event_message(
                    msg["id"], current.snapshot_for(current.person_for_user(user_id))
                )
            )

    connection.subscriptions[msg["id"]] = manager.async_add_listener(forward)
    connection.send_result(msg["id"])
    forward()
    return _HANDLED


@websocket_api.websocket_command(
    {
        vol.Required("type"): "twofold/answer",
        vol.Required("day"): str,
        vol.Required("text"): str,
    }
)
@_with_manager
def ws_answer(hass, connection, msg, manager, person):
    manager.answer(person, msg["day"], msg["text"])
    return {}


@websocket_api.websocket_command({vol.Required("type"): "twofold/skip"})
@_with_manager
def ws_skip(hass, connection, msg, manager, person):
    manager.skip(person)
    return {}


@websocket_api.websocket_command(
    {vol.Required("type"): "twofold/question/add", vol.Required("text"): str}
)
@_with_manager
def ws_question_add(hass, connection, msg, manager, person):
    manager.add_question(person, msg["text"])
    return {}


@websocket_api.websocket_command(
    {
        vol.Required("type"): "twofold/history",
        vol.Optional("before"): vol.Any(str, None),
        vol.Optional("limit", default=20): vol.All(int, vol.Range(min=1, max=100)),
    }
)
@_with_manager
def ws_history(hass, connection, msg, manager, person):
    if person not in manager.partners:
        return {"days": []}
    return {"days": manager.history(person, before=msg.get("before"), limit=msg["limit"])}


@callback
def async_register_websocket(hass: HomeAssistant) -> None:
    for command in (ws_subscribe, ws_answer, ws_skip, ws_question_add, ws_history):
        websocket_api.async_register_command(hass, command)
