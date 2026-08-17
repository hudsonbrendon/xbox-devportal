from aioresponses import aioresponses
from xbox_devportal import XboxDevPortal

BASE = "https://10.0.0.5:11443"

INFO = {"ComputerName": "XBOX", "OsVersion": "26100.9426", "Platform": "Xbox Series S"}
PERF = {"CpuLoad": 3, "TotalPages": 327680, "AvailablePages": 45557,
        "CommittedPages": 1624279, "PageSize": 4096,
        "GPUData": {"AvailableAdapters": [{"DedicatedMemory": 134217728,
                    "DedicatedMemoryUsed": 123781120}]}}
PROCS = {"Processes": [
    {"ImageName": "Xbox.Dashboard.exe", "PackageFullName": "Xbox.Dashboard_x", "PrivateWorkingSet": 90000000},
    {"ImageName": "RetroArch-msvcUWP.exe", "PackageFullName": "1e4c_1.19.0.0_x", "PrivateWorkingSet": 220000000},
    {"ImageName": "svchost.exe", "PrivateWorkingSet": 5000000}]}


async def test_info():
    with aioresponses() as m:
        m.get(f"{BASE}/api/os/info", payload=INFO)
        c = XboxDevPortal("10.0.0.5", "u", "p")
        info = await c.info()
        assert info.platform == "Xbox Series S"
        assert info.os_version == "26100.9426"
        await c.close()


async def test_system_perf_reads_gpu_from_first_adapter():
    with aioresponses() as m:
        m.get(f"{BASE}/api/resourcemanager/systemperf", payload=PERF)
        c = XboxDevPortal("10.0.0.5", "u", "p")
        p = await c.system_perf()
        assert p.cpu_load == 3
        assert p.gpu_dedicated_used == 123781120
        await c.close()


async def test_foreground_app_picks_largest_non_shell_uwp():
    with aioresponses() as m:
        m.get(f"{BASE}/api/resourcemanager/processes", payload=PROCS)
        c = XboxDevPortal("10.0.0.5", "u", "p")
        fg = await c.foreground_app()
        assert fg.image_name == "RetroArch-msvcUWP.exe"
        await c.close()


async def test_foreground_app_none_when_only_shell():
    with aioresponses() as m:
        m.get(f"{BASE}/api/resourcemanager/processes",
              payload={"Processes": [{"ImageName": "Xbox.Dashboard.exe",
                       "PackageFullName": "Xbox.Dashboard_x", "PrivateWorkingSet": 9}]})
        c = XboxDevPortal("10.0.0.5", "u", "p")
        assert await c.foreground_app() is None
        await c.close()
