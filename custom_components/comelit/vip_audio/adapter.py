"""Authenticated Home Assistant WebSocket bridge for ViP. GPL-3.0-or-later."""

from homeassistant.components import websocket_api
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import callback
import voluptuous as vol

from .session import AudioSession


async def async_setup_audio(hass, config):
    """Register commands without initiating a network connection."""
    config = vol.Schema(
        {
            vol.Required("host"): str,
            vol.Required("token"): vol.All(str, vol.Match(r"^[a-fA-F0-9]{32}$")),
            vol.Required("source"): vol.All(str, vol.Match(r"^[A-Za-z0-9#]{1,10}$")),
            vol.Required("entrance"): vol.All(str, vol.Match(r"^[A-Za-z0-9#]{1,10}$")),
        }
    )(config)
    active = {}

    @callback
    def stop():
        session = active.pop("session", None)
        active.clear()
        if session:
            session.close()

    @websocket_api.websocket_command(
        {
            vol.Required("type"): "comelit/vip_audio/start",
        }
    )
    @callback
    def start(hass, connection, msg):
        if not connection.user.is_admin:
            connection.send_error(msg["id"], "unauthorized", "Administrator required")
            return
        if active:
            connection.send_error(msg["id"], "busy", "Intercom already in use")
            return
        session = None

        @callback
        def deliver(event):
            if active.get("session") is not session:
                return
            connection.send_event(msg["id"], {**event, "subscription": msg["id"]})
            if event.get("state") == "closed":
                stop()

        def emit(event):
            hass.loop.call_soon_threadsafe(deliver, event)

        session = AudioSession(config, emit)
        active.update(session=session, connection=connection, subscription=msg["id"])

        @callback
        def unsubscribe():
            if active.get("session") is session:
                stop()

        connection.subscriptions[msg["id"]] = unsubscribe
        connection.send_result(msg["id"])
        session.start()

    @websocket_api.websocket_command(
        {
            vol.Required("type"): "comelit/vip_audio/control",
            vol.Required("subscription"): int,
            vol.Required("action"): vol.In(["heartbeat", "talk", "pcm", "stop"]),
            vol.Optional("enabled"): bool,
            vol.Optional("pcm"): str,
        }
    )
    @callback
    def control(hass, connection, msg):
        if (
            not connection.user.is_admin
            or active.get("connection") is not connection
            or active.get("subscription") != msg["subscription"]
        ):
            connection.send_error(msg["id"], "unauthorized", "Session owner required")
            return
        session = active["session"]
        try:
            action = msg["action"]
            if action == "stop":
                stop()
            elif action == "heartbeat":
                session.heartbeat()
            elif action == "talk":
                session.talk(msg.get("enabled", False))
                session.heartbeat()
            elif action == "pcm":
                session.send(msg.get("pcm", ""))
        except ValueError as exc:
            connection.send_error(msg["id"], "invalid_audio", str(exc))
            return
        connection.send_result(msg["id"])

    existing = hass.data.get("comelit", {}).get("vip_audio", {})
    prev_stop = existing.get("stop")
    if prev_stop is not None:
        prev_stop()

    websocket_api.async_register_command(hass, start)
    websocket_api.async_register_command(hass, control)
    unsub_stop = hass.bus.async_listen_once(
        EVENT_HOMEASSISTANT_STOP, lambda _event: stop()
    )

    @callback
    def teardown():
        stop()
        unsub_stop()
        vip_data = hass.data.get("comelit", {}).get("vip_audio")
        if vip_data and vip_data.get("stop") is teardown:
            hass.data["comelit"].pop("vip_audio", None)

    hass.data.setdefault("comelit", {})["vip_audio"] = {"stop": teardown}
    return teardown
