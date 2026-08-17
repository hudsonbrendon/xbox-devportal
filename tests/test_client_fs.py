from unittest.mock import AsyncMock, MagicMock, patch
import re

import pytest
from aioresponses import aioresponses

from xbox_devportal import XboxDevPortal
from xbox_devportal.exceptions import DevPortalError

BASE = "https://10.0.0.5:11443"


async def test_list_files_returns_items():
    with aioresponses() as m:
        m.get(re.compile(f"{BASE}/api/filesystem/apps/files.*"), payload={"Items": [{"Name": "retroarch.cfg"}]})
        c = XboxDevPortal("10.0.0.5", "u", "p")
        items = await c.list_files("1e4c_x", "//LocalState")
        assert items[0]["Name"] == "retroarch.cfg"
        await c.close()


async def test_install_polls_state(tmp_path):
    appx = tmp_path / "x.appx"
    appx.write_bytes(b"data")
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/machinename", payload={}, headers={"Set-Cookie": "CSRF-Token=t; Path=/"})
        m.post(re.compile(f"{BASE}/api/app/packagemanager/package.*"), status=202)
        m.get(f"{BASE}/api/app/packagemanager/state",
              payload={"Success": True, "Reason": "Success"})
        c = XboxDevPortal("10.0.0.5", "u", "p")
        await c.install(appx)  # não levanta
        await c.close()


async def test_install_uses_extended_timeout(tmp_path):
    from xbox_devportal.client import _INSTALL_TIMEOUT

    appx = tmp_path / "x.appx"
    appx.write_bytes(b"data")
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/machinename", payload={}, headers={"Set-Cookie": "CSRF-Token=t; Path=/"})
        m.post(re.compile(f"{BASE}/api/app/packagemanager/package.*"), status=202)
        m.get(f"{BASE}/api/app/packagemanager/state",
              payload={"Success": True, "Reason": "Success"})
        c = XboxDevPortal("10.0.0.5", "u", "p")
        await c.install(appx)
        posted = [call for key, calls in m.requests.items() if key[0] == "POST" for call in calls]
        assert posted[0].kwargs["timeout"] == _INSTALL_TIMEOUT
        await c.close()


async def test_install_raises_on_failure(tmp_path):
    appx = tmp_path / "x.appx"
    appx.write_bytes(b"data")
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/machinename", payload={}, headers={"Set-Cookie": "CSRF-Token=t; Path=/"})
        m.post(re.compile(f"{BASE}/api/app/packagemanager/package.*"), status=202)
        m.get(f"{BASE}/api/app/packagemanager/state",
              payload={"Success": False, "Code": 1, "Reason": "falhou"})
        c = XboxDevPortal("10.0.0.5", "u", "p")
        with pytest.raises(DevPortalError, match="falhou"):
            await c.install(appx)
        await c.close()


async def test_install_reads_file_via_to_thread(tmp_path, monkeypatch):
    appx = tmp_path / "x.appx"
    appx.write_bytes(b"data")
    calls = []
    orig_to_thread = __import__("asyncio").to_thread

    async def spy_to_thread(func, *a, **kw):
        calls.append(func)
        return await orig_to_thread(func, *a, **kw)

    monkeypatch.setattr("xbox_devportal.client.asyncio.to_thread", spy_to_thread)
    c = XboxDevPortal("10.0.0.5", "u", "p")
    resp = MagicMock()
    with patch.object(XboxDevPortal, "_request", AsyncMock(return_value=resp)):
        with patch.object(XboxDevPortal, "_json", AsyncMock(return_value={"Success": True})):
            await c.install(appx)
    assert len(calls) == 1
    assert calls[0].__func__ is type(appx).read_bytes and calls[0].__self__ == appx
    await c.close()


async def test_upload_file_closes_response(tmp_path):
    local = tmp_path / "retroarch.cfg"
    local.write_bytes(b"data")
    c = XboxDevPortal("10.0.0.5", "u", "p")
    resp = MagicMock()
    with patch.object(XboxDevPortal, "_request", AsyncMock(return_value=resp)):
        await c.upload_file("1e4c_x", "//LocalState", local)
    resp.close.assert_called_once()
    await c.close()


async def test_upload_file_reads_file_via_to_thread(tmp_path, monkeypatch):
    local = tmp_path / "retroarch.cfg"
    local.write_bytes(b"data")
    calls = []
    orig_to_thread = __import__("asyncio").to_thread

    async def spy_to_thread(func, *a, **kw):
        calls.append(func)
        return await orig_to_thread(func, *a, **kw)

    monkeypatch.setattr("xbox_devportal.client.asyncio.to_thread", spy_to_thread)
    c = XboxDevPortal("10.0.0.5", "u", "p")
    resp = MagicMock()
    with patch.object(XboxDevPortal, "_request", AsyncMock(return_value=resp)):
        await c.upload_file("1e4c_x", "//LocalState", local)
    assert len(calls) == 1
    assert calls[0].__func__ is type(local).read_bytes and calls[0].__self__ == local
    await c.close()


async def test_delete_file_closes_response():
    c = XboxDevPortal("10.0.0.5", "u", "p")
    resp = MagicMock()
    with patch.object(XboxDevPortal, "_request", AsyncMock(return_value=resp)):
        await c.delete_file("1e4c_x", "//LocalState", "retroarch.cfg")
    resp.close.assert_called_once()
    await c.close()


async def test_uninstall_closes_response():
    c = XboxDevPortal("10.0.0.5", "u", "p")
    resp = MagicMock()
    with patch.object(XboxDevPortal, "_request", AsyncMock(return_value=resp)):
        await c.uninstall("1e4c_x")
    resp.close.assert_called_once()
    await c.close()
