import aiohttp
import pytest
from aioresponses import aioresponses
from xbox_devportal import XboxDevPortal, AuthError, DevPortalUnreachable

BASE = "https://10.0.0.5:11443"


async def test_get_sends_request():
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/machinename", status=200, payload={"ComputerName": "XBOX"})
        c = XboxDevPortal("10.0.0.5", "u", "p")
        r = await c._request("GET", "/api/os/machinename")
        assert r.status == 200
        await c.close()


async def test_non_get_fetches_and_sends_csrf():
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/machinename", status=200, payload={"ComputerName": "XBOX"},
              headers={"Set-Cookie": "CSRF-Token=tok123; Path=/"})
        m.post(f"{BASE}/api/taskmanager/app", status=200)
        c = XboxDevPortal("10.0.0.5", "u", "p")
        r = await c._request("POST", "/api/taskmanager/app", headers={"Content-Length": "0"})
        assert r.status == 200
        # o header CSRF foi enviado no POST
        post_calls = [call for key, calls in m.requests.items()
                      if key[0] == "POST" for call in calls]
        assert post_calls[0].kwargs["headers"]["X-CSRF-Token"] == "tok123"
        await c.close()


async def test_401_raises_autherror():
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/machinename", status=401)
        c = XboxDevPortal("10.0.0.5", "u", "bad")
        with pytest.raises(AuthError):
            await c._request("GET", "/api/os/machinename")
        await c.close()


async def test_connection_failure_raises_unreachable():
    import aiohttp
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/machinename", exception=aiohttp.ClientConnectionError())
        c = XboxDevPortal("10.0.0.5", "u", "p")
        with pytest.raises(DevPortalUnreachable):
            await c._request("GET", "/api/os/machinename")
        await c.close()


async def test_csrf_fetch_connection_failure_raises_unreachable():
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/machinename", exception=aiohttp.ClientConnectionError())
        c = XboxDevPortal("10.0.0.5", "u", "p")
        with pytest.raises(DevPortalUnreachable):
            await c._request("POST", "/api/taskmanager/app", headers={"Content-Length": "0"})
        await c.close()


async def test_custom_timeout_used_by_session():
    custom = aiohttp.ClientTimeout(total=3)
    c = XboxDevPortal("10.0.0.5", "u", "p", timeout=custom)
    s = await c._ensure_session()
    assert s.timeout == custom
    await c.close()


async def test_default_timeout_when_not_given():
    from xbox_devportal.client import _DEFAULT_TIMEOUT
    c = XboxDevPortal("10.0.0.5", "u", "p")
    s = await c._ensure_session()
    assert s.timeout == _DEFAULT_TIMEOUT
    await c.close()


async def test_request_applies_default_timeout_on_injected_session():
    # sessão injetada de fora (como a async_get_clientsession do HA), sem timeout próprio
    injected = aiohttp.ClientSession()
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/machinename", status=200, payload={"ComputerName": "XBOX"})
        c = XboxDevPortal("10.0.0.5", "u", "p", session=injected)
        await c._request("GET", "/api/os/machinename")
        get_calls = [call for key, calls in m.requests.items()
                     if key[0] == "GET" for call in calls]
        assert get_calls[0].kwargs["timeout"] == c._timeout
        await c.close()
    await injected.close()
