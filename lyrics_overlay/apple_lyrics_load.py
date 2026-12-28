"""Open Apple Music's lyrics panel via UI Automation so lyrics are cached locally.

Apple Music for Windows only writes syllable-lyrics / ttmlLyrics files under its
INetCache after the lyrics view has been loaded. This module finds the
LyricsToggleButton and turns it On with TogglePattern when it is Off.

No mouse movement. May bring the Apple Music window to the foreground.
Does not read cookies, tokens, or call private Apple APIs.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any


CREATE_NO_WINDOW = 0x08000000

_PS_HELPER = r'''param(
  [Parameter(Mandatory=$true)][ValidateSet('status','on','off')][string]$Action
)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes

$proc = Get-Process AppleMusic -ErrorAction SilentlyContinue | Select-Object -First 1
if (-not $proc) {
  Write-Output '{"ok":false,"error":"no_process"}'
  exit 0
}
if ($proc.MainWindowHandle -eq 0) {
  Write-Output '{"ok":false,"error":"no_window"}'
  exit 0
}

$root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$proc.MainWindowHandle)
if (-not $root) {
  Write-Output '{"ok":false,"error":"no_root"}'
  exit 0
}

$idCond = New-Object System.Windows.Automation.PropertyCondition(
  [System.Windows.Automation.AutomationElement]::AutomationIdProperty,
  'LyricsToggleButton')
$btn = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $idCond)
if (-not $btn) {
  Write-Output '{"ok":false,"error":"no_button"}'
  exit 0
}

$toggle = $btn.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
$state = $toggle.Current.ToggleState.ToString()
$name = $btn.Current.Name

if ($Action -eq 'status') {
  Write-Output (@{ ok = $true; state = $state; name = $name; pid = $proc.Id } | ConvertTo-Json -Compress)
  exit 0
}

$wantOn = ($Action -eq 'on')
$isOn = ($state -eq 'On')
$toggled = $false
if ($isOn -ne $wantOn) {
  $toggle.Toggle()
  $toggled = $true
  Start-Sleep -Milliseconds 500
  $proc = Get-Process AppleMusic -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($proc -and $proc.MainWindowHandle -ne 0) {
    $root = [System.Windows.Automation.AutomationElement]::FromHandle([IntPtr]$proc.MainWindowHandle)
    $btn = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, $idCond)
    if ($btn) {
      $toggle = $btn.GetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern)
      $state = $toggle.Current.ToggleState.ToString()
    }
  }
}

Write-Output (@{
  ok = $true
  state = $state
  name = $name
  toggled = $toggled
  pid = $proc.Id
} | ConvertTo-Json -Compress)
'''

_helper_path: Path | None = None


def _helper_file() -> Path:
    """Write the PowerShell helper once into the user temp folder."""
    global _helper_path
    if _helper_path is not None and _helper_path.is_file():
        return _helper_path
    folder = Path(tempfile.gettempdir()) / "lyrics-overlay"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "apple_lyrics_toggle.ps1"
    path.write_text(_PS_HELPER, encoding="utf-8")
    _helper_path = path
    return path


def _run_action(action: str) -> dict[str, Any]:
    """Run the UI Automation helper. Returns a small result dict."""
    if sys.platform != "win32":
        return {"ok": False, "error": "not_windows"}
    try:
        completed = subprocess.run(
            [
                "powershell.exe",
                "-NoProfile",
                "-NonInteractive",
                "-ExecutionPolicy", "Bypass",
                "-File", str(_helper_file()),
                "-Action", action,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=20,
            creationflags=CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": str(exc)}

    text = (completed.stdout or "").strip().splitlines()
    line = next((ln for ln in reversed(text) if ln.strip().startswith("{")), "")
    if not line:
        err = (completed.stderr or "").strip()[:200]
        return {"ok": False, "error": err or f"exit_{completed.returncode}"}
    try:
        data = json.loads(line)
        if isinstance(data, dict):
            return data
    except ValueError:
        pass
    return {"ok": False, "error": "bad_json", "raw": line[:200]}


def lyrics_panel_state() -> dict[str, Any]:
    """Current lyrics toggle state: On / Off, or an error."""
    return _run_action("status")


def set_lyrics_panel(open_panel: bool) -> dict[str, Any]:
    """Turn the Apple Music lyrics panel On or Off. No-op if already in that state."""
    return _run_action("on" if open_panel else "off")


def ensure_apple_lyrics_loaded(*, close_afterwards: bool = True, settle_seconds: float = 1.2) -> dict[str, Any]:
    """Make Apple Music load lyrics for the current song into its local cache.

    If the lyrics panel is already open, leaves it alone.
    If it was closed, opens it (so Apple writes the cache). When close_afterwards
    is True, closes it again only if this call opened it.
    """
    status = lyrics_panel_state()
    if not status.get("ok"):
        return {"ok": False, "opened_by_us": False, **status}

    if status.get("state") == "On":
        return {
            "ok": True,
            "opened_by_us": False,
            "already_on": True,
            "state": "On",
            "closed_afterwards": False,
        }

    opened = set_lyrics_panel(True)
    if not opened.get("ok"):
        return {"ok": False, "opened_by_us": False, **opened}

    opened_by_us = bool(opened.get("toggled"))
    if settle_seconds > 0:
        time.sleep(settle_seconds)

    closed_afterwards = False
    if close_afterwards and opened_by_us:
        closed = set_lyrics_panel(False)
        closed_afterwards = bool(closed.get("ok") and closed.get("toggled"))
        return {
            "ok": True,
            "opened_by_us": True,
            "already_on": False,
            "state": closed.get("state", ""),
            "closed_afterwards": closed_afterwards,
        }

    return {
        "ok": True,
        "opened_by_us": opened_by_us,
        "already_on": False,
        "state": opened.get("state", ""),
        "closed_afterwards": False,
    }
