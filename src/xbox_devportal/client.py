import asyncio
import base64
import json as _json_mod
from pathlib import Path
from urllib.parse import quote
import aiohttp

from .exceptions import AuthError, DevPortalError, DevPortalUnreachable
from .models import (DeviceInfo, Package, Process, SystemPerf, Setting, SmbShare,
                     XboxInfo, XboxUser)

_CSRF_PATH = "/api/os/machinename"
_SHELL = {"Xbox.Dashboard", "Xbox.Guide", "Microsoft.Xbox.DevHome", "XdashLauncher"}
_DEFAULT_TIMEOUT = aiohttp.ClientTimeout(total=10)
# instalação envia arquivos grandes (appx de emulador = centenas de MB); folga maior
_INSTALL_TIMEOUT = aiohttp.ClientTimeout(total=600)


class XboxDevPortal:
    def __init__(self, host, username, password, port=11443, session=None,
                 timeout: aiohttp.ClientTimeout | None = None):
        self._host, self._port = host, port
        self._auth = aiohttp.BasicAuth(username, password)
        self._ext_session = session
        self._session = session
        self._csrf: str | None = None
        self._timeout = timeout or _DEFAULT_TIMEOUT

    @property
    def base_url(self) -> str:
        return f"https://{self._host}:{self._port}"

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None:
            self._session = aiohttp.ClientSession(timeout=self._timeout)
        return self._session

    async def _fetch_csrf(self) -> str | None:
        s = await self._ensure_session()
        try:
            async with s.get(f"{self.base_url}{_CSRF_PATH}", auth=self._auth, ssl=False) as r:
                if r.status == 401:
                    raise AuthError("credenciais inválidas")
                tok = r.cookies.get("CSRF-Token")
                self._csrf = tok.value if tok else None
        except (aiohttp.ClientError, TimeoutError) as e:
            raise DevPortalUnreachable(str(e)) from e
        return self._csrf

    async def _request(self, method, path, *, _retry=True, **kw):
        s = await self._ensure_session()
        headers = dict(kw.pop("headers", {}) or {})
        cookies = dict(kw.pop("cookies", {}) or {})
        kw.setdefault("timeout", self._timeout)
        if method.upper() != "GET":
            if self._csrf is None:
                await self._fetch_csrf()
            if self._csrf:
                headers["X-CSRF-Token"] = self._csrf
                cookies["CSRF-Token"] = self._csrf
        try:
            r = await s.request(method, f"{self.base_url}{path}", auth=self._auth,
                                 ssl=False, headers=headers, cookies=cookies, **kw)
        except (aiohttp.ClientError, TimeoutError) as e:
            raise DevPortalUnreachable(str(e)) from e
        if r.status == 401:
            r.close()
            raise AuthError("credenciais inválidas")
        if r.status == 403 and method.upper() != "GET" and _retry:
            r.close()
            self._csrf = None
            return await self._request(method, path, _retry=False,
                                       headers=headers, cookies=cookies, **kw)
        return r

    async def close(self):
        if self._ext_session is None and self._session is not None:
            await self._session.close()
            self._session = None

    async def _json(self, path):
        r = await self._request("GET", path)
        return await r.json(content_type=None)

    async def info(self) -> DeviceInfo:
        d = await self._json("/api/os/info")
        return DeviceInfo(d.get("ComputerName", ""), d.get("OsVersion", ""), d.get("Platform", ""))

    async def system_perf(self) -> SystemPerf:
        d = await self._json("/api/resourcemanager/systemperf")
        adapters = d.get("GPUData", {}).get("AvailableAdapters", [{}])
        gpu = adapters[0] if adapters else {}
        return SystemPerf(
            cpu_load=d.get("CpuLoad", 0), total_pages=d.get("TotalPages", 0),
            available_pages=d.get("AvailablePages", 0), committed_pages=d.get("CommittedPages", 0),
            page_size=d.get("PageSize", 4096), gpu_dedicated=gpu.get("DedicatedMemory", 0),
            gpu_dedicated_used=gpu.get("DedicatedMemoryUsed", 0))

    async def processes(self) -> list[Process]:
        d = await self._json("/api/resourcemanager/processes")
        return [Process(p.get("ImageName", ""), p.get("PackageFullName"),
                        p.get("PrivateWorkingSet", 0)) for p in d.get("Processes", [])]

    async def foreground_app(self) -> Process | None:
        procs = [p for p in await self.processes()
                 if p.package_full_name and p.package_full_name.split("_")[0] not in _SHELL]
        return max(procs, key=lambda p: p.private_working_set, default=None)

    def _b64(self, s: str) -> str:
        return base64.b64encode(s.encode()).decode()

    async def packages(self, sideloaded_only: bool = False) -> list[Package]:
        d = await self._json("/api/app/packagemanager/packages")
        pkgs = [Package(p.get("Name", ""), p.get("PackageFullName", ""),
                        p.get("PackageRelativeId", ""), p.get("CanUninstall", False))
                for p in d.get("InstalledPackages", [])]
        return [p for p in pkgs if p.is_sideloaded] if sideloaded_only else pkgs

    async def _resolve(self, package) -> Package:
        if isinstance(package, Package):
            return package
        for p in await self.packages():
            if p.package_full_name == package:
                return p
        raise ValueError(f"pacote não encontrado: {package}")

    async def launch(self, package) -> None:
        pkg = await self._resolve(package)
        q = f"?appid={self._b64(pkg.package_relative_id)}&package={self._b64(pkg.package_full_name)}"
        r = await self._request("POST", f"/api/taskmanager/app{q}", headers={"Content-Length": "0"})
        r.close()

    async def terminate(self, package) -> None:
        pkg = await self._resolve(package)
        r = await self._request("DELETE", f"/api/taskmanager/app?package={self._b64(pkg.package_full_name)}")
        r.close()

    async def settings(self) -> dict[str, Setting]:
        d = await self._json("/ext/settings")
        out = {}
        for s in d.get("Settings", []):
            opts = s.get("OptionsVariants") or s.get("Options") or []
            out[s["Name"]] = Setting(s["Name"], str(s.get("Value", "")), tuple(opts))
        return out

    async def set_setting(self, name: str, value: str) -> None:
        r = await self._request("POST", "/ext/settings",
                                data=_json_mod.dumps({name: value}),
                                headers={"Content-Type": "application/json"})
        r.close()

    async def sandbox(self) -> str:
        return (await self._json("/ext/xboxlive/sandbox")).get("Sandbox", "")

    async def smb_credentials(self) -> SmbShare:
        d = await self._json("/ext/smb/developerfolder")
        return SmbShare(d.get("Path", ""), d.get("Username", ""), d.get("Password", ""))

    async def screenshot(self) -> bytes:
        r = await self._request("GET", "/ext/screenshot")
        return await r.read()

    async def restart(self) -> None:
        r = await self._request("POST", "/api/control/restart", headers={"Content-Length": "0"})
        r.close()

    async def shutdown(self) -> None:
        r = await self._request("POST", "/api/control/shutdown", headers={"Content-Length": "0"})
        r.close()

    async def list_files(self, package_full_name: str, path: str) -> list[dict]:
        q = f"?knownfolderid=LocalAppData&packagefullname={package_full_name}&path={quote(path, safe='')}"
        return (await self._json(f"/api/filesystem/apps/files{q}")).get("Items", [])

    async def upload_file(self, package_full_name, path, local_path, remote_name=None):
        local_path = Path(local_path)
        name = remote_name or local_path.name
        q = f"?knownfolderid=LocalAppData&packagefullname={package_full_name}&path={quote(path, safe='')}"
        data = await asyncio.to_thread(local_path.read_bytes)
        form = aiohttp.FormData()
        form.add_field("file", data, filename=name)
        r = await self._request("POST", f"/api/filesystem/apps/file{q}", data=form)
        r.close()

    async def delete_file(self, package_full_name, path, filename):
        q = (f"?knownfolderid=LocalAppData&packagefullname={package_full_name}"
             f"&path={quote(path, safe='')}&filename={quote(filename, safe='')}")
        r = await self._request("DELETE", f"/api/filesystem/apps/file{q}")
        r.close()

    async def install(self, local_path: Path):
        local_path = Path(local_path)
        data = await asyncio.to_thread(local_path.read_bytes)
        form = aiohttp.FormData()
        form.add_field(local_path.name, data, filename=local_path.name)
        r = await self._request("POST", f"/api/app/packagemanager/package?package={quote(local_path.name)}",
                                data=form, timeout=_INSTALL_TIMEOUT)
        r.close()
        for _ in range(60):
            state = await self._json("/api/app/packagemanager/state")
            if state.get("Success") is True:
                return
            if state.get("Success") is False and state.get("Code", 0) != 0:
                raise DevPortalError(state.get("Reason", "instalação falhou"))
            await asyncio.sleep(1)
        raise DevPortalError("timeout aguardando instalação")

    async def uninstall(self, package_full_name: str):
        r = await self._request("DELETE", f"/api/app/packagemanager/package?package={quote(package_full_name)}")
        r.close()

    async def xbox_info(self) -> XboxInfo:
        """Identidade do console via /ext/xbox/info.

        Mais rica que /api/os/info: traz ConsoleType (codinome), serial, ConsoleId e a
        expiracao do certificado do devkit — o Dev Mode para de funcionar quando vence.
        """
        d = await self._json("/ext/xbox/info")
        return XboxInfo(
            os_version=d.get("OsVersion", ""),
            dev_mode=d.get("DevMode", ""),
            os_edition=d.get("OsEdition", ""),
            console_type=d.get("ConsoleType", ""),
            console_id=d.get("ConsoleId", ""),
            device_id=d.get("DeviceId", ""),
            serial_number=d.get("SerialNumber", ""),
            devkit_certificate_expiration=int(d.get("DevkitCertificateExpirationTime", 0)),
        )

    async def users(self) -> list[XboxUser]:
        """Usuarios da conta no console via /ext/user."""
        d = await self._json("/ext/user")
        return [XboxUser(
            user_id=u.get("UserId", 0),
            email_address=u.get("EmailAddress", ""),
            gamertag=u.get("Gamertag", ""),
            xbox_user_id=str(u.get("XboxUserId", "")),
            signed_in=bool(u.get("SignedIn", False)),
            auto_sign_in=bool(u.get("AutoSignIn", False)),
        ) for u in d.get("Users", [])]

    async def controller_count(self) -> int:
        """Quantos controles fisicos estao conectados."""
        d = await self._json("/ext/remoteinput/controllers")
        return int(d.get("ConnectedControllerCount", 0))

    async def disconnect_controllers(self) -> None:
        """Desliga todos os controles fisicos (DELETE documentado; responde 204)."""
        r = await self._request("DELETE", "/ext/remoteinput/controllers")
        r.close()

    async def press_gamepad_button(self, button: str, hold: float = 0.06) -> None:
        """Pressiona e solta um botao de gamepad via WebSocket /ext/remoteinput.

        Frame binario: [0x01 (KeyCodes), keycode, 0x01 apertar / 0x00 soltar].
        O botao Xbox/guide (Nexus) nao existe na tabela da API — nao ha como envia-lo.
        """
        keycode = GAMEPAD_BUTTONS.get(button.lower())
        if keycode is None:
            raise ValueError(
                f"botao desconhecido: {button!r}; validos: {sorted(GAMEPAD_BUTTONS)}")
        s = await self._ensure_session()
        try:
            async with s.ws_connect(
                f"wss://{self._host}:{self._port}/ext/remoteinput",
                ssl=False, headers={"Authorization": self._auth.encode()},
            ) as ws:
                await ws.send_bytes(bytes([0x01, keycode, 0x01]))
                await asyncio.sleep(hold)
                await ws.send_bytes(bytes([0x01, keycode, 0x00]))
        except (aiohttp.ClientError, TimeoutError) as e:
            raise DevPortalUnreachable(str(e)) from e


# Keycodes de gamepad do /ext/remoteinput (tabela VK_GAMEPAD_* da doc UWP).
GAMEPAD_BUTTONS = {
    "a": 0xC3, "b": 0xC4, "x": 0xC5, "y": 0xC6,
    "right_shoulder": 0xC7, "left_shoulder": 0xC8,
    "left_trigger": 0xC9, "right_trigger": 0xCA,
    "dpad_up": 0xCB, "dpad_down": 0xCC, "dpad_left": 0xCD, "dpad_right": 0xCE,
    "menu": 0xCF, "view": 0xD0,
    "left_thumbstick": 0xD1, "right_thumbstick": 0xD2,
    "left_thumbstick_up": 0xD3, "left_thumbstick_down": 0xD4,
    "left_thumbstick_right": 0xD5, "left_thumbstick_left": 0xD6,
    "right_thumbstick_up": 0xD7, "right_thumbstick_down": 0xD8,
    "right_thumbstick_right": 0xD9, "right_thumbstick_left": 0xDA,
}
