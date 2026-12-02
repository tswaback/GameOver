"""Win32 calls and the current-user Task Scheduler definition."""

import ctypes as C
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes as W
from pathlib import Path
from uuid import UUID
from xml.sax.saxutils import escape

from .countdown import Clock

WM_POWERBROADCAST = 0x0218
WM_TIMECHANGE = 0x001E
WM_WTSSESSION_CHANGE = 0x02B1
PBT_APMRESUMESUSPEND = 7
PBT_APMRESUMEAUTOMATIC = 18
WTS_SESSION_LOCK = 7
WTS_SESSION_UNLOCK = 8
CREATE_NO_WINDOW = 0x08000000
LOG = logging.getLogger(__name__)


def _api(dll, name, result, *args):
    fn = getattr(C.WinDLL(dll, use_last_error=True), name)
    fn.restype = result
    fn.argtypes = args
    return fn


class SingleInstance:
    def __init__(self, sid: str):
        create = _api("kernel32", "CreateMutexW", W.HANDLE, C.c_void_p, W.BOOL, W.LPCWSTR)
        C.set_last_error(0)
        self.handle = create(None, False, rf"Local\GameOVER-{sid}")
        error = C.get_last_error()
        if not self.handle:
            raise C.WinError(error)
        self.acquired = error != 183

    def close(self):
        if self.handle:
            _api("kernel32", "CloseHandle", W.BOOL, W.HANDLE)(self.handle)
            self.handle = None


class Windows:
    def __init__(self):
        self.uptime = _api("kernel32", "GetTickCount64", C.c_uint64)
        self.lock_api = _api("user32", "LockWorkStation", W.BOOL)
        self.register = _api("wtsapi32", "WTSRegisterSessionNotification", W.BOOL, W.HWND, W.DWORD)
        self.unregister = _api("wtsapi32", "WTSUnRegisterSessionNotification", W.BOOL, W.HWND)
        self.query = _api(
            "wtsapi32",
            "WTSQuerySessionInformationW",
            W.BOOL,
            W.HANDLE,
            W.DWORD,
            C.c_int,
            C.POINTER(C.c_void_p),
            C.POINTER(W.DWORD),
        )
        self.free = _api("wtsapi32", "WTSFreeMemory", None, C.c_void_p)
        self.mci = _api("winmm", "mciSendStringW", W.DWORD, W.LPCWSTR, W.LPWSTR, W.UINT, W.HWND)
        self.boot = self._boot_id()
        self.audio = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gameover-audio")

    @staticmethod
    def _boot_id() -> str | None:
        # SYSTEM_BOOT_ENVIRONMENT_INFORMATION begins with a boot GUID.
        query = _api(
            "ntdll",
            "NtQuerySystemInformation",
            C.c_long,
            C.c_int,
            C.c_void_p,
            W.ULONG,
            C.POINTER(W.ULONG),
        )
        buffer = C.create_string_buffer(32)
        if query(90, buffer, len(buffer), None) >= 0 and any(buffer.raw[:16]):
            return str(UUID(bytes_le=buffer.raw[:16]))
        LOG.warning("Boot identifier unavailable. Using the persisted UTC deadline.")
        return None

    def now(self) -> Clock:
        return Clock(time.time_ns() // 1_000_000, self.uptime(), self.boot)

    def lock(self) -> bool:
        if self.lock_api():
            return True
        LOG.warning("LockWorkStation failed (%s)", C.get_last_error())
        return False

    def is_locked(self) -> bool | None:
        pointer, size = C.c_void_p(), W.DWORD()
        if not self.query(None, 0xFFFFFFFF, 25, C.byref(pointer), C.byref(size)):
            return None
        try:
            # WTSINFOEX level 1 has an 8-byte aligned union. The first fields
            # within the union are the session ID, connect state, and flags.
            if (
                not pointer.value
                or size.value < 20
                or W.DWORD.from_address(pointer.value).value != 1
            ):
                return None
            flag = C.c_int32.from_address(pointer.value + 16).value
            return {0: True, 1: False}.get(flag)
        finally:
            self.free(pointer)

    def play(self, path: Path) -> None:
        self.audio.submit(self._play, path)

    def _play(self, path: Path) -> None:
        self._stop_audio()
        code = self.mci(f'open "{path}" type mpegvideo alias gameover_cue', None, 0, None)
        if code == 0:
            code = self.mci("play gameover_cue from 0", None, 0, None)
        if code:
            LOG.warning("MP3 playback failed (MCI %s)", code)
            self._stop_audio()

    def _stop_audio(self) -> None:
        self.mci("close gameover_cue", None, 0, None)

    def stop_audio(self) -> None:
        self.audio.submit(self._stop_audio)

    def close(self):
        self.stop_audio()
        self.audio.shutdown()


def state_dir() -> Path:
    return Path(os.environ["LOCALAPPDATA"]) / "GameOVER"


def _system_command(name: str, *arguments: str) -> bytes:
    system32 = Path(os.environ["SystemRoot"]) / "System32"
    result = subprocess.run(
        [str(system32 / name), *arguments],
        capture_output=True,
        timeout=15,
        creationflags=CREATE_NO_WINDOW,
        check=False,
    )
    if result.returncode:
        message = (result.stderr or result.stdout).decode("oem", errors="replace").strip()
        raise OSError(message or f"{name} returned {result.returncode}.")
    return result.stdout


def current_sid() -> str:
    result = _system_command("whoami.exe", "/user", "/fo", "csv", "/nh")
    matches = re.findall(rb"S-1-(?:[0-9]+-)*[0-9]+", result)
    if not matches:
        raise RuntimeError("The Windows account SID could not be determined.")
    return matches[-1].decode("ascii")


def task_name(sid: str) -> str:
    return f"GameOVER-{sid}"


def task_xml(sid: str, executable: Path, arguments: str) -> str:
    subscription = """<QueryList><Query Id="0" Path="System"><Select Path="System">
    *[System[(Provider[@Name='Microsoft-Windows-Power-Troubleshooter'] and EventID=1)
    or (Provider[@Name='Microsoft-Windows-Kernel-Power'] and EventID=107)]]
    </Select></Query></QueryList>"""
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>GameOVER parental countdown for this account</Description></RegistrationInfo>
  <Triggers>
    <LogonTrigger><Enabled>true</Enabled><UserId>{sid}</UserId></LogonTrigger>
    <EventTrigger><Enabled>true</Enabled><Subscription>{escape(subscription)}</Subscription></EventTrigger>
    <SessionStateChangeTrigger>
      <Enabled>true</Enabled><UserId>{sid}</UserId><StateChange>SessionUnlock</StateChange>
    </SessionStateChangeTrigger>
  </Triggers>
  <Principals>
    <Principal id="ParentTimerUser">
      <UserId>{sid}</UserId><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel>
    </Principal>
  </Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
    <RestartOnFailure><Interval>PT1M</Interval><Count>3</Count></RestartOnFailure>
  </Settings>
  <Actions Context="ParentTimerUser">
    <Exec>
      <Command>{escape(str(executable))}</Command>
      <Arguments>{escape(arguments)}</Arguments>
      <WorkingDirectory>{escape(str(executable.parent))}</WorkingDirectory>
    </Exec>
  </Actions>
</Task>
"""


def install_startup(sid: str) -> None:
    if getattr(sys, "frozen", False):
        executable = Path(sys.executable)
        arguments = "--scheduled"
    else:
        executable = Path(sys.executable).with_name("pythonw.exe")
        arguments = subprocess.list2cmdline(
            [str(Path(__file__).resolve().parents[1] / "main.py"), "--scheduled"]
        )
    with tempfile.TemporaryDirectory(prefix="startup-", dir=state_dir()) as directory:
        path = Path(directory) / "GameOVER.xml"
        path.write_text(task_xml(sid, executable, arguments), encoding="utf-16")
        _system_command("schtasks.exe", "/Create", "/TN", task_name(sid), "/XML", str(path), "/F")
