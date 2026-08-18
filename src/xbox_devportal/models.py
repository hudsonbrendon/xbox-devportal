from dataclasses import dataclass

_MB = 1024 * 1024


@dataclass(frozen=True, slots=True)
class DeviceInfo:
    computer_name: str
    os_version: str
    platform: str


@dataclass(frozen=True, slots=True)
class SystemPerf:
    cpu_load: int
    total_pages: int
    available_pages: int
    committed_pages: int
    page_size: int
    gpu_dedicated: int
    gpu_dedicated_used: int

    @property
    def memory_used_mb(self) -> int:
        return (self.total_pages - self.available_pages) * self.page_size // _MB

    @property
    def memory_available_mb(self) -> int:
        return self.available_pages * self.page_size // _MB

    @property
    def gpu_memory_used_mb(self) -> int:
        return self.gpu_dedicated_used // _MB


@dataclass(frozen=True, slots=True)
class Process:
    image_name: str
    package_full_name: str | None
    private_working_set: int

    @property
    def memory_mb(self) -> int:
        return self.private_working_set // _MB


@dataclass(frozen=True, slots=True)
class Package:
    name: str
    package_full_name: str
    package_relative_id: str
    can_uninstall: bool

    @property
    def is_sideloaded(self) -> bool:
        return self.can_uninstall


@dataclass(frozen=True, slots=True)
class Setting:
    name: str
    value: str
    options: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SmbShare:
    path: str
    username: str
    password: str


@dataclass(frozen=True, slots=True)
class XboxInfo:
    """Identidade do console via /ext/xbox/info (mais rica que /api/os/info)."""

    os_version: str
    dev_mode: str
    os_edition: str
    console_type: str        # codinome: Lockhart = Series S, Anaconda = Series X
    console_id: str
    device_id: str
    serial_number: str
    devkit_certificate_expiration: int   # epoch (s); o Dev Mode para quando expira


@dataclass(frozen=True, slots=True)
class XboxUser:
    """Usuario da conta no console, via /ext/user."""

    user_id: int
    email_address: str
    gamertag: str
    xbox_user_id: str
    signed_in: bool
    auto_sign_in: bool
