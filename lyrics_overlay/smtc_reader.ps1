# Reads the Windows "now playing" session (SMTC) and prints one JSON line per poll.
# Read-only: it never controls or changes playback.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File smtc_reader.ps1 [-IntervalMs 500] [-Once]
param(
    [int]$IntervalMs = 500,
    [switch]$Once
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
