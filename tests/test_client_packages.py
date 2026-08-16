import base64
import re
import pytest
from aioresponses import aioresponses
from xbox_devportal import XboxDevPortal, Package

BASE = "https://10.0.0.5:11443"
PKGS = {"InstalledPackages": [
    {"Name": "Guide", "PackageFullName": "Xbox.Guide_x", "PackageRelativeId": "Xbox.Guide_x!App", "CanUninstall": False},
    {"Name": "RetroArch", "PackageFullName": "1e4c_1.19.0.0_x", "PackageRelativeId": "1e4c_x!App", "CanUninstall": True}]}


async def test_packages_all_and_sideloaded():
    with aioresponses() as m:
        m.get(f"{BASE}/api/app/packagemanager/packages", payload=PKGS, repeat=True)
        c = XboxDevPortal("10.0.0.5", "u", "p")
        assert len(await c.packages()) == 2
        side = await c.packages(sideloaded_only=True)
        assert [p.name for p in side] == ["RetroArch"]
        await c.close()


async def test_launch_encodes_appid_and_package():
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/machinename", payload={}, headers={"Set-Cookie": "CSRF-Token=t; Path=/"})
        m.post(re.compile(f"{BASE}/api/taskmanager/app.*"), status=200)
        c = XboxDevPortal("10.0.0.5", "u", "p")
        pkg = Package("RetroArch", "1e4c_1.19.0.0_x", "1e4c_x!App", True)
        await c.launch(pkg)
        posted = [k for k in m.requests if k[0] == "POST"][0]
        q = posted[1].query
        assert q["appid"] == base64.b64encode(b"1e4c_x!App").decode()
        assert q["package"] == base64.b64encode(b"1e4c_1.19.0.0_x").decode()
        await c.close()


async def test_terminate_encodes_package():
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/machinename", payload={}, headers={"Set-Cookie": "CSRF-Token=t; Path=/"})
        m.delete(re.compile(f"{BASE}/api/taskmanager/app.*"), status=200)
        c = XboxDevPortal("10.0.0.5", "u", "p")
        pkg = Package("RetroArch", "1e4c_1.19.0.0_x", "1e4c_x!App", True)
        await c.terminate(pkg)
        deleted = [k for k in m.requests if k[0] == "DELETE"][0]
        q = deleted[1].query
        assert q["package"] == base64.b64encode(b"1e4c_1.19.0.0_x").decode()
        await c.close()


async def test_resolve_by_string():
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/machinename", payload={}, headers={"Set-Cookie": "CSRF-Token=t; Path=/"})
        m.get(f"{BASE}/api/app/packagemanager/packages", payload=PKGS, repeat=True)
        m.post(re.compile(f"{BASE}/api/taskmanager/app.*"), status=200)
        c = XboxDevPortal("10.0.0.5", "u", "p")
        await c.launch("1e4c_1.19.0.0_x")
        posted = [k for k in m.requests if k[0] == "POST"][0]
        q = posted[1].query
        assert q["appid"] == base64.b64encode(b"1e4c_x!App").decode()
        await c.close()


async def test_resolve_raises_for_unknown_package():
    with aioresponses() as m:
        m.get(f"{BASE}/api/app/packagemanager/packages", payload=PKGS)
        c = XboxDevPortal("10.0.0.5", "u", "p")
        with pytest.raises(ValueError, match="pacote não encontrado"):
            await c.launch("pacote-que-nao-existe")
        await c.close()


async def test_launch_closes_response():
    from unittest.mock import AsyncMock, MagicMock, patch
    c = XboxDevPortal("10.0.0.5", "u", "p")
    resp = MagicMock()
    with patch.object(XboxDevPortal, "_request", AsyncMock(return_value=resp)):
        pkg = Package("RetroArch", "1e4c_1.19.0.0_x", "1e4c_x!App", True)
        await c.launch(pkg)
    resp.close.assert_called_once()
    await c.close()


async def test_terminate_closes_response():
    from unittest.mock import AsyncMock, MagicMock, patch
    c = XboxDevPortal("10.0.0.5", "u", "p")
    resp = MagicMock()
    with patch.object(XboxDevPortal, "_request", AsyncMock(return_value=resp)):
        pkg = Package("RetroArch", "1e4c_1.19.0.0_x", "1e4c_x!App", True)
        await c.terminate(pkg)
    resp.close.assert_called_once()
    await c.close()
