from aioresponses import aioresponses
from xbox_devportal import XboxDevPortal

BASE = "https://10.0.0.5:11443"
SETTINGS = {"Settings": [
    {"Name": "TVResolution", "Value": "1080p", "OptionsVariants": ["720p", "1080p", "2160p"]},
    {"Name": "AllowHDR", "Value": "true"}]}


async def test_settings_parses_options():
    with aioresponses() as m:
        m.get(f"{BASE}/ext/settings", payload=SETTINGS)
        c = XboxDevPortal("10.0.0.5", "u", "p")
        s = await c.settings()
        assert s["TVResolution"].options == ("720p", "1080p", "2160p")
        assert s["AllowHDR"].options == ()
        assert s["AllowHDR"].value == "true"
        await c.close()


async def test_sandbox():
    with aioresponses() as m:
        m.get(f"{BASE}/ext/xboxlive/sandbox", payload={"Sandbox": "XDKS.1"})
        c = XboxDevPortal("10.0.0.5", "u", "p")
        assert await c.sandbox() == "XDKS.1"
        await c.close()


async def test_smb_credentials():
    with aioresponses() as m:
        m.get(f"{BASE}/ext/smb/developerfolder",
              payload={"Path": "D:\\Dev", "Username": "DevToolsUser", "Password": "x"})
        c = XboxDevPortal("10.0.0.5", "u", "p")
        smb = await c.smb_credentials()
        assert smb.username == "DevToolsUser"
        await c.close()


async def test_screenshot_returns_bytes():
    with aioresponses() as m:
        m.get(f"{BASE}/ext/screenshot", body=b"\x89PNG\r\n")
        c = XboxDevPortal("10.0.0.5", "u", "p")
        data = await c.screenshot()
        assert data.startswith(b"\x89PNG")
        await c.close()


async def test_set_setting_closes_response():
    from unittest.mock import AsyncMock, MagicMock, patch
    c = XboxDevPortal("10.0.0.5", "u", "p")
    resp = MagicMock()
    with patch.object(XboxDevPortal, "_request", AsyncMock(return_value=resp)):
        await c.set_setting("TVResolution", "1080p")
    resp.close.assert_called_once()
    await c.close()


async def test_restart_closes_response():
    from unittest.mock import AsyncMock, MagicMock, patch
    c = XboxDevPortal("10.0.0.5", "u", "p")
    resp = MagicMock()
    with patch.object(XboxDevPortal, "_request", AsyncMock(return_value=resp)):
        await c.restart()
    resp.close.assert_called_once()
    await c.close()


async def test_shutdown_closes_response():
    from unittest.mock import AsyncMock, MagicMock, patch
    c = XboxDevPortal("10.0.0.5", "u", "p")
    resp = MagicMock()
    with patch.object(XboxDevPortal, "_request", AsyncMock(return_value=resp)):
        await c.shutdown()
    resp.close.assert_called_once()
    await c.close()
