class DevPortalError(Exception):
    """Base error for the Device Portal client."""


class AuthError(DevPortalError):
    """401 — credenciais inválidas."""


class DevPortalUnreachable(DevPortalError):
    """Timeout ou falha de conexão."""
