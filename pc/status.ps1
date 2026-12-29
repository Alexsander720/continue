[CmdletBinding()]
param(
    [switch]$Json,
    [switch]$NonInteractive,
    [string]$FixtureProfile,
    [string]$FixtureSteam,
    [string]$FixturePython
)
. (Join-Path $PSScriptRoot 'windows_common.ps1')
if ($Json) { $WarningPreference = 'SilentlyContinue'; $InformationPreference = 'SilentlyContinue' }
try {
    $context = Initialize-ContinueContext $FixtureProfile $FixtureSteam $FixturePython
    [void](Assert-ContinueSafePath $context.Manifest $context.Root)
    $manifest = Read-ContinueJson $context.Manifest
    Assert-ContinueManifest $manifest -ProfileOnly
    # Status remains useful if Steam was moved or removed. Never probe a stale
    # receipt's flag or relax the installer's ownership check.
    $steam = try { Get-ContinueSteamPath } catch { $null }
    $steamLocation = if (-not $steam) { 'missing' } elseif ($manifest -and $manifest.steam -ne $steam) { 'moved' } else { 'current' }
    $cdp = Get-ContinueCdpState
    $mode = if ($manifest -and $manifest.mode -eq 'owner-theme') { 'owner-theme' } else { 'full' }
    $controlPort = 8793
    if ($mode -eq 'owner-theme') {
        $readyPath = Join-Path $context.Root 'service_ready.json'
        [void](Assert-ContinueSafePath $readyPath $context.Root)
        $ready = try { Read-ContinueJson $readyPath } catch { $null }
        $controlPort = if ($ready -and ($ready.media_port -is [int] -or $ready.media_port -is [long]) -and $ready.media_port -ge 1024 -and $ready.media_port -le 65535) { [int]$ready.media_port } else { 0 }
    }
    $media = if ($controlPort -gt 0) { Get-ContinueMediaState $controlPort } else { 'closed' }
    $processes = @(Get-ContinueService $manifest)
    $running = $processes.Count -gt 0
    $health = if ($media -eq 'continue') { Get-ContinueHealth $controlPort } else { $null }
    $healthOwned = $health -and $health.service -eq 'ContinueBigPicture' -and $health.pid -in @($processes | ForEach-Object { $_.ProcessId }) -and $health.version -eq $manifest.version
    $injection = if ($healthOwned -and $health.injection) { $health.injection } else { 'unavailable' }
    $steamRunning = $steam -and (Test-ContinueSteamRunning $steam)
    $flag = $steam -and (Test-Path -LiteralPath (Join-Path $steam '.cef-enable-remote-debugging') -PathType Leaf)
    $task = Get-ContinueTask
    $ownedTask = Test-ContinueOwnedTask $task $manifest
    $latest = $null; $lastLine = $null
    if (Test-Path -LiteralPath $context.Logs) {
        [void](Assert-ContinueSafePath $context.Logs $context.Root)
        $latest = Get-ChildItem -LiteralPath $context.Logs -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($latest) { [void](Assert-ContinueSafePath $latest.FullName $context.Root); $lastLine = Get-Content -LiteralPath $latest.FullName -Tail 1 -Encoding UTF8 }
    }
    $hint = if ($steamLocation -eq 'missing') { 'Steam was not found. Open it in this Windows account and check again.' }
        elseif ($steamLocation -eq 'moved') { 'The Steam folder has changed. Check the recorded installation before repairing Continue?.' }
        elseif (-not $manifest) { 'Continue? is not installed. Unpack the PC ZIP and double-click setup.cmd.' }
        elseif (-not $steamRunning) { 'Steam is not running. Start it and open the page of a game.' }
        elseif ($media -eq 'other' -and $mode -eq 'full') { 'Port 8793 is taken by another program. Close that program, then run setup.cmd.' }
        elseif ($cdp -eq 'other') { 'Port 8080 is taken by another program, or Steam answers in a way Continue? does not know. Close that program and restart Steam.' }
        elseif (-not $flag) { 'The file .cef-enable-remote-debugging is missing from the Steam folder. Run setup.cmd, then restart Steam.' }
        elseif ($cdp -eq 'closed') { 'Steam has not opened the debugging port yet. Close your games and restart Steam.' }
        elseif (-not $ownedTask) { 'The task that starts Continue? is missing. Run setup.cmd.' }
        elseif (-not $running) { 'Continue? is not running. Run setup.cmd. If it stops again, look at the end of the log.' }
        elseif ($mode -eq 'owner-theme' -and $media -ne 'continue') { 'Continue? is not answering. Run setup.cmd and leave your personal card service running.' }
        elseif ($mode -eq 'full' -and -not $healthOwned) { 'Continue? is running but not answering. Run setup.cmd. pc\diagnose.ps1 shows more.' }
        elseif ($mode -eq 'full' -and $injection -ne 'injected') { 'Continue? is running and waiting for Steam. Open the page of a game. If nothing changes, run pc\diagnose.ps1.' }
        elseif ($mode -eq 'owner-theme') { 'Continue? works next to your personal card service. Open Big Picture to see it.' }
        else { 'Continue? works. Open the page of a game, in Big Picture or in the ordinary window.' }
    $status = [ordered]@{
        injection = $injection; health = $health; health_owned = [bool]$healthOwned
        installed = [bool]$manifest; version = $(if ($manifest) { $manifest.version } else { $null })
        app = $context.App; service_running = [bool]$running; task_owned = [bool]$ownedTask
        steam_running = [bool]$steamRunning; steam_location = $steamLocation; debug_flag = [bool]$flag; cdp = $cdp
        cdp_port = 8080; media_port = $(if ($mode -eq 'full') { 8793 } else { $null }); media = $media; mode = $mode; control_port = $controlPort; cache_bytes = (Get-ContinueCacheBytes)
        last_log = $(if ($latest) { $latest.FullName } else { $null }); last_log_line = $lastLine
        hint = $hint
    }
    if ($Json) { $status | ConvertTo-Json -Depth 5 }
    else {
        Write-Host $hint
        Write-Host ''
        Write-Host "Version: $($status.version)"
        Write-Host "Continue? is running: $($status.service_running); starts with Windows: $($status.task_owned); state in Steam: $injection"
        Write-Host "Steam is running: $steamRunning; debugging file: $flag; port 8080: $cdp; port $controlPort`: $media; mode: $mode"
        Write-Host "Folder: $($status.app); downloads: $([math]::Round($status.cache_bytes / 1MB)) MB"
        Write-Host "Log: $($status.last_log)"
        if ($lastLine) { Write-Host "Last line of the log: $lastLine" }
    }
    exit 0
} catch {
    [Console]::Error.WriteLine('Continue status: ' + $_.Exception.Message)
    exit 1
}
