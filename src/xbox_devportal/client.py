import aiohttp

from .exceptions import AuthError, DevPortalUnreachable

_CSRF_PATH = "/api/os/machinename"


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
