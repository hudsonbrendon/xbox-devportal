import aiohttp

from .exceptions import AuthError, DevPortalUnreachable
from .models import DeviceInfo, Process, SystemPerf

_CSRF_PATH = "/api/os/machinename"
_SHELL = {"Xbox.Dashboard", "Xbox.Guide", "Microsoft.Xbox.DevHome", "XdashLauncher"}


class XboxDevPortal:
    def __init__(self, host, username, password, port=11443, session=None):
        self._host, self._port = host, port
        self._auth = aiohttp.BasicAuth(username, password)
        self._ext_session = session
        self._session = session
        self._csrf: str | None = None

    @property
    def base_url(self) -> str:
        return f"https://{self._host}:{self._port}"

    async def _ensure_session(self) -> aiohttp.ClientSession:
        if self._session is None:
            self._session = aiohttp.ClientSession()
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
            raise AuthError("credenciais inválidas")
        if r.status == 403 and method.upper() != "GET" and _retry:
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
