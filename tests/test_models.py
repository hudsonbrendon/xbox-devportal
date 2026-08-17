# tests/test_models.py
from xbox_devportal import DeviceInfo, SystemPerf, Package, Process


def test_systemperf_converts_pages_to_mb():
    p = SystemPerf(cpu_load=1, total_pages=327680, available_pages=45557,
                   committed_pages=1624279, page_size=4096,
                   gpu_dedicated=134217728, gpu_dedicated_used=123781120)
    assert p.memory_used_mb == (327680 - 45557) * 4096 // (1024 * 1024)
    assert p.gpu_memory_used_mb == 123781120 // (1024 * 1024)


def test_package_sideloaded_flag():
    sys_pkg = Package("Guide", "Xbox.Guide_x", "Xbox.Guide_x!App", can_uninstall=False)
    ra = Package("RetroArch", "1e4c_1.19.0.0_x", "1e4c_x!App", can_uninstall=True)
    assert sys_pkg.is_sideloaded is False
    assert ra.is_sideloaded is True


def test_process_memory_mb():
    assert Process("RetroArch-msvcUWP.exe", "1e4c_x", 19922944).memory_mb == 19
