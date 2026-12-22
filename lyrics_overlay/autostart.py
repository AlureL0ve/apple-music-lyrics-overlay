
"""Start the lyrics overlay automatically when the user signs in to Windows.

Uses a shortcut in the current user's Startup folder
(%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Startup). A shortcut stores the
working directory, so the overlay starts in its own folder. No administrator
rights are needed. The shortcut points at the program that is running now:
LyricsOverlay.exe when packaged, or pythonw.exe -m lyrics_overlay from source.
The shortcut is written directly through the Windows Shell COM interface.
"""
from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes
from pathlib import Path

from .paths import app_dir

SHORTCUT_NAME = "Lyrics Overlay (auto start).lnk"


def startup_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(base) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def shortcut_path() -> Path:
    return startup_dir() / SHORTCUT_NAME


def launch_target() -> tuple[str, str, str]:
    """(target, arguments, working directory) for the program that is running."""
    root = app_dir()
    if getattr(sys, "frozen", False):
        return str(Path(sys.executable).resolve()), "", str(root)
    exe = Path(sys.executable).resolve()
    pythonw = exe.with_name("pythonw.exe")
    if pythonw.exists():
        exe = pythonw
    return str(exe), "-m lyrics_overlay", str(root)


def is_enabled() -> bool:
    try:
        return shortcut_path().is_file()
    except OSError:
        return False


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD),
                ("Data3", wintypes.WORD), ("Data4", ctypes.c_ubyte * 8)]


def _guid(text: str) -> _GUID:
    g = _GUID()
    ctypes.oledll.ole32.CLSIDFromString(text, ctypes.byref(g))
    return g


def _method(ptr: ctypes.c_void_p, index: int, *argtypes):
    vtbl = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
    proto = ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *argtypes)
    return proto(vtbl[index])


def _release(ptr: ctypes.c_void_p) -> None:
    _method(ptr, 2)(ptr)


def _write_shortcut(link: Path, target: str, args: str, workdir: str, icon: str | None) -> None:
    ole32 = ctypes.oledll.ole32
    hr = ole32.CoInitializeEx(None, 0x2)  # apartment threaded
    initialized = hr >= 0
    shell_link = ctypes.c_void_p()
    persist = ctypes.c_void_p()
    try:
        clsid = _guid("{00021401-0000-0000-C000-000000000046}")  # CLSID_ShellLink
        iid = _guid("{000214F9-0000-0000-C000-000000000046}")    # IID_IShellLinkW
        ole32.CoCreateInstance(ctypes.byref(clsid), None, 0x1, ctypes.byref(iid), ctypes.byref(shell_link))
        p = shell_link
        _method(p, 20, wintypes.LPCWSTR)(p, target)                    # SetPath
        _method(p, 11, wintypes.LPCWSTR)(p, args)                      # SetArguments
        _method(p, 9, wintypes.LPCWSTR)(p, workdir)                    # SetWorkingDirectory
        _method(p, 15, ctypes.c_int)(p, 7)                             # SetShowCmd SW_SHOWMINNOACTIVE
        if icon:
            _method(p, 17, wintypes.LPCWSTR, ctypes.c_int)(p, icon, 0)  # SetIconLocation
        iid_pf = _guid("{0000010B-0000-0000-C000-000000000046}")       # IID_IPersistFile
        _method(p, 0, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))(
            p, ctypes.byref(iid_pf), ctypes.byref(persist))            # QueryInterface
        _method(persist, 6, wintypes.LPCWSTR, wintypes.BOOL)(persist, str(link), True)  # Save
    finally:
        if persist:
            _release(persist)
        if shell_link:
            _release(shell_link)
        if initialized:
            ole32.CoUninitialize()


def read_shortcut(link: Path | None = None) -> dict[str, str]:
    """Target, arguments and working directory stored in a shortcut (for checks)."""
    link = link or shortcut_path()
    ole32 = ctypes.oledll.ole32
    hr = ole32.CoInitializeEx(None, 0x2)
    initialized = hr >= 0
    shell_link = ctypes.c_void_p()
    persist = ctypes.c_void_p()
    out: dict[str, str] = {}
    try:
        clsid = _guid("{00021401-0000-0000-C000-000000000046}")
        iid = _guid("{000214F9-0000-0000-C000-000000000046}")
        ole32.CoCreateInstance(ctypes.byref(clsid), None, 0x1, ctypes.byref(iid), ctypes.byref(shell_link))
        p = shell_link
        iid_pf = _guid("{0000010B-0000-0000-C000-000000000046}")
        _method(p, 0, ctypes.POINTER(_GUID), ctypes.POINTER(ctypes.c_void_p))(
            p, ctypes.byref(iid_pf), ctypes.byref(persist))
        _method(persist, 5, wintypes.LPCWSTR, wintypes.DWORD)(persist, str(link), 0)  # Load
        buf = ctypes.create_unicode_buffer(1024)
        _method(p, 3, wintypes.LPWSTR, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD)(p, buf, 1024, None, 0)  # GetPath
        out["target"] = buf.value
        buf = ctypes.create_unicode_buffer(1024)
        _method(p, 10, wintypes.LPWSTR, ctypes.c_int)(p, buf, 1024)  # GetArguments
        out["arguments"] = buf.value
        buf = ctypes.create_unicode_buffer(1024)
        _method(p, 8, wintypes.LPWSTR, ctypes.c_int)(p, buf, 1024)  # GetWorkingDirectory
        out["working_directory"] = buf.value
    finally:
        if persist:
            _release(persist)
        if shell_link:
            _release(shell_link)
        if initialized:
            ole32.CoUninitialize()
    return out


def set_enabled(enabled: bool) -> bool:
    """Create or remove the Startup shortcut. Returns True if the change succeeded."""
    link = shortcut_path()
    try:
        if not enabled:
            if link.exists():
                link.unlink()
            return not link.exists()
        target, args, workdir = launch_target()
        link.parent.mkdir(parents=True, exist_ok=True)
        icon = app_dir() / "lyrics_overlay.ico"
        _write_shortcut(link, target, args, workdir, str(icon) if icon.exists() else None)
        return link.is_file()
    except Exception:
        return False
