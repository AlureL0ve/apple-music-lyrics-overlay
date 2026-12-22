# Reads the Windows "now playing" session (SMTC) and prints one JSON line per poll.
# Read-only: it never controls or changes playback.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File smtc_reader.ps1 [-IntervalMs 500] [-Once]
# Playback control (one-shot, Apple Music session only): ... -File smtc_reader.ps1 -Command prev|toggle|next
param(
    [int]$IntervalMs = 500,
    [switch]$Once,
    [string]$Command = ''
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
Add-Type -AssemblyName System.Runtime.WindowsRuntime

$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq ('IAsyncOperation' + [char]96 + '1')
})[0]

function Await($WinRtTask, $ResultType) {
    $netTask = $asTaskGeneric.MakeGenericMethod($ResultType).Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}

$mgrType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType = WindowsRuntime]
$propsType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType = WindowsRuntime]

$manager = $null

function Emit($obj) {
    [Console]::Out.WriteLine(($obj | ConvertTo-Json -Compress -Depth 3))
    [Console]::Out.Flush()
}

if ($Command -ne '') {
    try {
        $manager = Await ($mgrType::RequestAsync()) $mgrType
        $sessions = @($manager.GetSessions())
        $session = $sessions | Where-Object { $_.SourceAppUserModelId -like 'AppleInc.AppleMusicWin*' } | Select-Object -First 1
        if ($null -eq $session) { $session = $sessions | Where-Object { $_.SourceAppUserModelId -like '*AppleMusic*' } | Select-Object -First 1 }
        if ($null -eq $session) {
            Emit @{ ok = $true; session = $false; sent = $false }
            exit 0
        }
        switch ($Command.ToLower()) {
            'prev'   { $sent = [bool](Await ($session.TrySkipPreviousAsync()) ([bool])) }
            'next'   { $sent = [bool](Await ($session.TrySkipNextAsync()) ([bool])) }
            'toggle' { $sent = [bool](Await ($session.TryTogglePlayPauseAsync()) ([bool])) }
            default  { Emit @{ ok = $false; error = 'unknown command' }; exit 2 }
        }
        Emit @{ ok = $true; session = $true; sent = $sent; app = [string]$session.SourceAppUserModelId }
        exit 0
    }
    catch {
        Emit @{ ok = $false; error = [string]$_.Exception.Message }
        exit 1
    }
}

while ($true) {
    try {
        if ($null -eq $manager) {
            $manager = Await ($mgrType::RequestAsync()) $mgrType
        }

        # Prefer the Apple Music session; otherwise use the current session.
        $sessions = @($manager.GetSessions())
        $session = $sessions | Where-Object { $_.SourceAppUserModelId -like 'AppleInc.AppleMusicWin*' } | Select-Object -First 1
        if ($null -eq $session) { $session = $sessions | Where-Object { $_.SourceAppUserModelId -like '*AppleMusic*' } | Select-Object -First 1 }
        if ($null -eq $session) { $session = $manager.GetCurrentSession() }

        if ($null -eq $session) {
            Emit @{ ok = $true; session = $false }
        }
        else {
            $props = Await ($session.TryGetMediaPropertiesAsync()) $propsType
            $pb = $session.GetPlaybackInfo()
            $tl = $session.GetTimelineProperties()
            $rate = 1.0
            if ($null -ne $pb.PlaybackRate) { $rate = [double]$pb.PlaybackRate }
            Emit @{
                ok       = $true
                session  = $true
                app      = [string]$session.SourceAppUserModelId
                title    = [string]$props.Title
                artist   = [string]$props.Artist
                album    = [string]$props.AlbumTitle
                status   = [string]$pb.PlaybackStatus
                position = [math]::Round($tl.Position.TotalSeconds, 3)
                duration = [math]::Round($tl.EndTime.TotalSeconds, 3)
                updated  = [math]::Round(($tl.LastUpdatedTime.UtcDateTime - [datetime]'1970-01-01').TotalSeconds, 3)
                rate     = $rate
                now      = [math]::Round(([datetime]::UtcNow - [datetime]'1970-01-01').TotalSeconds, 3)
            }
        }
    }
    catch {
        $manager = $null
        Emit @{ ok = $false; error = [string]$_.Exception.Message }
    }

    if ($Once) { break }
    Start-Sleep -Milliseconds $IntervalMs
}
