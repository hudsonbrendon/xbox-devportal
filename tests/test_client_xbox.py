"""Testes da superficie estendida: /ext/xbox/info, /ext/user, controles e remoteinput.

Payloads copiados de um Xbox Series S real (Lockhart), nao inventados.
"""
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from aioresponses import aioresponses

from xbox_devportal import XboxDevPortal, DevPortalUnreachable

BASE = "https://10.0.0.5:11443"

XBOX_INFO = {
    "OsVersion": "10.0.26100.9426 (xb_flt_2608ge.260805-2200)",
    "DevMode": "Universal Windows App Devkit",
    "OsEdition": "August 2026",
    "ConsoleType": "Lockhart",
    "ConsoleId": "fc2e882b.da781302.d95ce169.16d77f0c.01",
    "DeviceId": "F4001DA0057F0978",
    "SerialNumber": "218131213717",
    "DevkitCertificateExpirationTime": 1792168903,
}
USERS = {"Users": [{
    "UserId": 16, "EmailAddress": "dev@example.com", "AgeGroup": "Adult",
    "AutoSignIn": True, "Gamertag": "hud7796",
    "XboxUserId": "2535419684726904", "SignedIn": True,
}]}


async def test_xbox_info_parses_real_payload():
    with aioresponses() as m:
        m.get(f"{BASE}/ext/xbox/info", payload=XBOX_INFO)
        c = XboxDevPortal("10.0.0.5", "u", "p")
        i = await c.xbox_info()
        assert i.console_type == "Lockhart"
        assert i.serial_number == "218131213717"
        assert i.devkit_certificate_expiration == 1792168903
        await c.close()


async def test_users_parses_signed_in_user():
    with aioresponses() as m:
        m.get(f"{BASE}/ext/user", payload=USERS)
        c = XboxDevPortal("10.0.0.5", "u", "p")
        us = await c.users()
        assert len(us) == 1
        assert us[0].gamertag == "hud7796"
        assert us[0].signed_in is True
        assert us[0].auto_sign_in is True
        await c.close()


async def test_controller_count():
    with aioresponses() as m:
        m.get(f"{BASE}/ext/remoteinput/controllers", payload={"ConnectedControllerCount": 2})
        c = XboxDevPortal("10.0.0.5", "u", "p")
        assert await c.controller_count() == 2
        await c.close()


async def test_disconnect_controllers_deletes_and_closes():
    c = XboxDevPortal("10.0.0.5", "u", "p")
    resp = MagicMock()
    with patch.object(XboxDevPortal, "_request", AsyncMock(return_value=resp)) as req:
        await c.disconnect_controllers()
    req.assert_awaited_once_with("DELETE", "/ext/remoteinput/controllers")
    resp.close.assert_called_once()
    await c.close()


class _FakeWS:
    def __init__(self):
        self.frames = []

    async def send_bytes(self, b):
        self.frames.append(bytes(b))

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False


async def test_press_gamepad_button_sends_down_then_up():
    c = XboxDevPortal("10.0.0.5", "u", "p")
    ws = _FakeWS()
    session = MagicMock()
    session.ws_connect = MagicMock(return_value=ws)
    with patch.object(XboxDevPortal, "_ensure_session", AsyncMock(return_value=session)):
        await c.press_gamepad_button("dpad_up", hold=0)
    assert ws.frames == [bytes([0x01, 0xCB, 0x01]), bytes([0x01, 0xCB, 0x00])]
    url = session.ws_connect.call_args[0][0]
    assert url == "wss://10.0.0.5:11443/ext/remoteinput"
    await c.close()


async def test_press_gamepad_button_rejects_unknown():
    c = XboxDevPortal("10.0.0.5", "u", "p")
    with pytest.raises(ValueError, match="botao desconhecido"):
        await c.press_gamepad_button("nexus")
    await c.close()


async def test_press_gamepad_button_wraps_connection_error():
    import aiohttp
    c = XboxDevPortal("10.0.0.5", "u", "p")
    session = MagicMock()
    session.ws_connect = MagicMock(side_effect=aiohttp.ClientConnectionError("x"))
    with patch.object(XboxDevPortal, "_ensure_session", AsyncMock(return_value=session)):
        with pytest.raises(DevPortalUnreachable):
            await c.press_gamepad_button("a")
    await c.close()
