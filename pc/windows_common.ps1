# Shared, readable Windows lifecycle helpers. All OS effects pass through these
# functions. Explicit fixture profiles never call real registry/task/process APIs.
$ErrorActionPreference = 'Stop'

function Read-ContinueJson([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    $options = @{}
    # PowerShell 7.5+ otherwise converts ISO strings to dates and loses precision
    # on a receipt round-trip. Windows PowerShell 5.1 has no DateKind parameter.
    if ((Get-Command ConvertFrom-Json).Parameters.ContainsKey('DateKind')) {
        $options['DateKind'] = 'String'
    }
    return ([IO.File]::ReadAllText($Path, [Text.Encoding]::UTF8) | ConvertFrom-Json @options)
}

function Write-ContinueJson([string]$Path, $Value) {
    $temp = "$Path.tmp-$([guid]::NewGuid().ToString('N'))"
    $backup = "$temp.previous"
    $encoded = ($Value | ConvertTo-Json -Depth 12) + "`n"
    $bytes = (New-Object Text.UTF8Encoding $false).GetBytes($encoded)
    $stream = [IO.File]::Open($temp,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
    try {
        try { $stream.Write($bytes,0,$bytes.Length); $stream.Flush($true) } finally { $stream.Dispose() }
        # Windows PowerShell 5 marshals a bare $null string argument as an empty
        # path. A real temporary backup keeps File.Replace atomic on that host.
        if ([IO.File]::Exists($Path)) {
            [IO.File]::Replace($temp, $Path, $backup)
            # Replace committed the new journal. Cleanup must never signal a failed write.
            try { [IO.File]::Delete($backup) }
            catch { Write-Warning "Could not remove the previous JSON file: $($_.Exception.Message)" -WarningAction Continue }
        }
        else { [IO.File]::Move($temp, $Path) }
    } catch {
        # A successful Move or Replace already consumed our temporary file.
        if ([IO.File]::Exists($temp)) { [IO.File]::Delete($temp) }
        throw
    }
}

function Assert-ContinueSafePath([string]$Path, [string]$Root, [switch]$AllowRoot) {
    $absolute = [IO.Path]::GetFullPath($Path).TrimEnd('\', '/')
    $base = [IO.Path]::GetFullPath($Root).TrimEnd('\', '/')
    $inside = $absolute.StartsWith($base + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)
    if (-not $inside -and -not ($AllowRoot -and $absolute.Equals($base, [StringComparison]::OrdinalIgnoreCase))) {
        throw "Path is outside the Continue profile: $absolute"
    }
    # Lexical containment alone does not protect a recursive remove from junctions.
    $cursor = $absolute
    while ($cursor) {
        if (Test-Path -LiteralPath $cursor) {
            $entry = Get-Item -LiteralPath $cursor -Force
            if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw "Linked paths are not allowed: $cursor" }
        }
        $parent = [IO.Path]::GetDirectoryName($cursor)
        if ($parent -eq $cursor) { break }
        $cursor = $parent
    }
    return $absolute
}

function Initialize-ContinueContext([string]$FixtureProfile, [string]$FixtureSteam, [string]$FixturePython) {
    $fixture = -not [string]::IsNullOrWhiteSpace($FixtureProfile)
    if (-not $fixture -and ($FixtureSteam -or $FixturePython)) { throw 'FixtureSteam/FixturePython require an explicit FixtureProfile.' }
    if ($fixture) {
        $profile = [IO.Path]::GetFullPath($FixtureProfile).TrimEnd('\', '/')
        $marker = Read-ContinueJson (Join-Path $profile '.continue-fixture-profile')
        if (-not $marker -or -not $marker.fixture -or $marker.profile -ne $profile -or $marker.steam -ne $FixtureSteam) {
            throw 'Fixture mode requires an exact .continue-fixture-profile marker; no real operations were run.'
        }
        [void](Assert-ContinueSafePath $FixtureSteam $profile)
        if (-not $FixturePython -or -not (Test-Path -LiteralPath $FixturePython -PathType Leaf)) { throw 'FixturePython must name a fake Python file.' }
        [void](Assert-ContinueSafePath $FixturePython $profile)
        $local = Join-Path $profile 'LocalAppData'
        $statePath = Join-Path $profile 'fixture_state.json'
    } else {
        if ($env:OS -ne 'Windows_NT') { throw 'Continue for PC requires Windows 10 or 11.' }
        if ([string]::IsNullOrWhiteSpace($env:LOCALAPPDATA)) { throw 'LOCALAPPDATA is unavailable for this user.' }
        $local = [IO.Path]::GetFullPath($env:LOCALAPPDATA)
        $profile = $env:USERPROFILE
        $statePath = $null
    }
    $root = Join-Path $local 'Continue'
    [void](Assert-ContinueSafePath $root $local)
    $script:ContinueContext = [pscustomobject]@{
        Fixture = $fixture; Profile = $profile; Local = $local; Root = $root
        App = (Join-Path $root 'app'); Data = (Join-Path $root 'data'); Logs = (Join-Path $root 'logs')
        Manifest = (Join-Path $root 'install.json'); FixtureSteam = $FixtureSteam
        Recovery = (Join-Path $root 'uninstall-recovery.json')
        FixturePython = $FixturePython; StatePath = $statePath; TaskName = 'ContinueBigPicture'
    }
    return $script:ContinueContext
}

function Get-ContinueFixtureState {
    if (-not $script:ContinueContext.Fixture) { throw 'Fixture state was requested outside fixture mode.' }
    $state = Read-ContinueJson $script:ContinueContext.StatePath
    if (-not $state) {
        $state = [pscustomobject]@{ task = $null; operations = @(); service_running = $false; steam_running = $false; cdp = 'closed' }
    }
    foreach ($key in @('service_running', 'steam_running')) {
        if (-not $state.PSObject.Properties[$key]) { $state | Add-Member -NotePropertyName $key -NotePropertyValue $false }
    }
    if (-not $state.PSObject.Properties['cdp']) { $state | Add-Member -NotePropertyName 'cdp' -NotePropertyValue 'closed' }
    return $state
}

function Test-ContinueRecordedSteam($Manifest) {
    try { return ((Get-ContinueSteamPath) -eq $Manifest.steam) } catch { return $false }
}

function Remove-ContinueOwnedDebugFlag($Manifest) {
    if (-not (Test-ContinueRecordedSteam $Manifest)) {
        Write-Host 'Steam debug flag preserved: the recorded Steam installation is missing or moved; ownership is uncertain. Inspect the old flag manually.'
        return
    }
    if (-not $Manifest.debug_flag_created -or -not (Test-Path -LiteralPath $Manifest.debug_flag)) { return }
    [void](Assert-ContinueSafePath $Manifest.debug_flag $Manifest.steam)
    $flag = Get-Item -LiteralPath $Manifest.debug_flag -Force
    if ($flag.PSIsContainer -or $flag.Length -ne 0) { Write-Host 'The Steam debug flag was changed after installation and has been preserved.'; return }
    if ($Manifest.debug_flag_stamp -and $flag.LastWriteTimeUtc.Ticks.ToString() -ne $Manifest.debug_flag_stamp) {
        Write-Host 'The Steam debug flag was replaced after installation and has been preserved.'; return
    }
    if (Test-ContinueSharedDebugConsumer) { Write-Host 'Steam debug flag preserved: active GameHubBigPicture also uses local Steam debugging.'; return }
    Remove-Item -LiteralPath $Manifest.debug_flag -Force
}

function Remove-ContinueInstallFlagStage($Journal) {
    if (-not $Journal.flag_stage -or -not (Test-ContinueRecordedSteam $Journal.next)) { return }
    $candidate = Join-Path $Journal.next.steam $Journal.flag_stage
    [void](Assert-ContinueSafePath $candidate $Journal.next.steam)
    if (Test-Path -LiteralPath $candidate -PathType Leaf) {
        $item = Get-Item -LiteralPath $candidate -Force
        if ($item.Length -eq 0 -and $item.LastWriteTimeUtc.Ticks.ToString() -eq $Journal.next.debug_flag_stamp) {
            Remove-Item -LiteralPath $candidate -Force
        }
    }
}

function Restore-ContinueInstallTransaction([switch]$FromBootstrap, [switch]$PassThru, [switch]$ProfileOnly) {
    $ctx = $script:ContinueContext
    $path = Join-Path $ctx.Root 'install-transaction.json'
    [void](Assert-ContinueSafePath $path $ctx.Root)
    if (-not (Test-Path -LiteralPath $path)) { return }
    if ((Get-Item -LiteralPath $path).Length -gt 65536) { throw 'Invalid install transaction.' }
    $journal = Read-ContinueJson $path
    if ($journal.schema -ne 1 -or $journal.state -notin @('prepared','started','committed') -or
        $journal.stage -notmatch '^app-stage-[a-f0-9]{32}$' -or $journal.backup -notmatch '^app-backup-[a-f0-9]{32}$') { throw 'Invalid install transaction.' }
    Assert-ContinueManifest $journal.old -ProfileOnly:$ProfileOnly
    Assert-ContinueManifest $journal.next -ProfileOnly:$ProfileOnly
    if ($journal.state -eq 'committed' -and -not $journal.next) { throw 'Invalid committed install transaction.' }
    if ($journal.flag_stage -and ($journal.flag_stage -notmatch '^\.continue-debug-[a-f0-9]{32}\.tmp$' -or
        -not $journal.next -or $journal.next.debug_flag_stamp -notmatch '^\d{15,19}$')) { throw 'Invalid debugging-flag transaction.' }
    $current = Read-ContinueJson $ctx.Manifest
    Assert-ContinueManifest $current -ProfileOnly:$ProfileOnly
    if ($current -and -not ($journal.old -and $current.install_id -eq $journal.old.install_id) -and
        -not ($journal.next -and $current.install_id -eq $journal.next.install_id)) { throw 'Install recovery found unrelated ownership; recovery files preserved.' }
    $task = Get-ContinueTask
    if ($task -and -not (Test-ContinueOwnedTask $task $journal.old) -and -not (Test-ContinueOwnedTask $task $journal.next)) {
        throw 'Install recovery found an unrelated task; recovery files preserved.'
    }
    $stage = Join-Path $ctx.Root $journal.stage
    $backup = Join-Path $ctx.Root $journal.backup
    foreach ($item in @($stage,$backup,$ctx.App)) { [void](Assert-ContinueSafePath $item $ctx.Root) }
    if ($journal.flag_stage -and (Test-ContinueRecordedSteam $journal.next)) {
        [void](Assert-ContinueSafePath (Join-Path $journal.next.steam $journal.flag_stage) $journal.next.steam)
    }
    if ((Test-Path -LiteralPath $backup) -and -not $journal.old) { throw 'Install backup has no previous owner; recovery files preserved.' }
    if ($journal.state -eq 'committed') {
        if (-not (Test-Path -LiteralPath (Join-Path $ctx.App 'pc\gamehub_bp.py') -PathType Leaf)) { throw 'Committed app is missing; recovery files preserved.' }
        try { Remove-ContinuePath $backup }
        catch { Write-Warning "Could not remove the previous app backup: $($_.Exception.Message)" -WarningAction Continue }
    } elseif (Test-Path -LiteralPath $backup) {
        # A prepared transaction never started its replacement service. When
        # invoked by the stable task, stopping that task would kill the very
        # recovery process holding this lock before it can restore the app.
        if ($journal.next -and $journal.state -eq 'started') {
            # The trial starts directly, even if registration has since disappeared.
            Stop-ContinueService $journal.next -DirectOnly:$FromBootstrap
        }
        if ($journal.next -and (Test-ContinueOwnedTask $task $journal.next)) {
            if ($journal.state -ne 'started' -and -not $FromBootstrap) { Stop-ContinueService $journal.next }
            if (-not $FromBootstrap) { Stop-ContinueTask $journal.next }
        } elseif ($journal.old -and -not $FromBootstrap) {
            Stop-ContinueService $journal.old; Stop-ContinueTask $journal.old
        }
        Remove-ContinuePath $ctx.App
        Move-Item -LiteralPath $backup -Destination $ctx.App
        Write-ContinueJson $ctx.Manifest $journal.old
        Register-ContinueTask $journal.old
    } elseif ($journal.old) {
        if (-not (Test-Path -LiteralPath $ctx.App)) { throw 'Previous app and backup are both missing; recovery files preserved.' }
        Write-ContinueJson $ctx.Manifest $journal.old
    } else {
        # A trial without proven readiness rolls back even if registration finished.
        $current = Read-ContinueJson $ctx.Manifest
        Assert-ContinueManifest $current -ProfileOnly:$ProfileOnly
        if ($journal.state -ne 'committed') {
            # Persist removal authority before clearing the sole install journal.
            if ($journal.next) {
                Write-ContinueJson $ctx.Recovery (New-ContinueRecovery $journal.next 'retained' $null)
                Stop-ContinueService $journal.next -DirectOnly:$FromBootstrap
                if (-not $FromBootstrap) { Stop-ContinueTask $journal.next }
                Unregister-ContinueTask $journal.next
                Remove-ContinueOwnedDebugFlag $journal.next
            }
            Remove-ContinuePath $ctx.App
            Remove-ContinuePath $ctx.Manifest
        }
    }
    if ($journal.state -ne 'committed' -and $journal.old -and $journal.flag_stage) {
        # A repair can recreate a missing flag. Its new identity must not be
        # left behind with the restored previous manifest's older receipt.
        Remove-ContinueOwnedDebugFlag $journal.next
    }
    Remove-ContinueInstallFlagStage $journal
    Remove-ContinuePath $stage
    Remove-ContinuePath $path
    if ($PassThru) { return $journal }
}

function Remove-ContinueOrphanBackups {
    # Only names this installer generates, and only when no journal still refers to them.
    $ctx = $script:ContinueContext
    if (Test-Path -LiteralPath (Join-Path $ctx.Root 'install-transaction.json')) { return }
    foreach ($item in @(Get-ChildItem -LiteralPath $ctx.Root -Directory -Force | Where-Object { $_.Name -cmatch '^app-backup-[a-f0-9]{32}$' })) {
        [void](Assert-ContinueSafePath $item.FullName $ctx.Root)
        Remove-ContinuePath $item.FullName
    }
}

function Clear-ContinueCommittedInstall($Recovery) {
    # A later setup can retry cleanup under the lifecycle lock.
    $ctx = $script:ContinueContext
    try {
        Remove-ContinuePath (Join-Path $ctx.Root 'install-transaction.json')
        if ($Recovery -and -not $Recovery.startup_movie) { Remove-ContinuePath $ctx.Recovery }
        Remove-ContinueOrphanBackups
    } catch {
        Write-Warning "Continue? was installed, but cleanup is pending: $($_.Exception.Message)" -WarningAction Continue
    }
}

function Install-ContinueBootstrap([string]$SourceRoot) {
    foreach ($pair in @(@('public_bootstrap.py','bootstrap.py'), @('recover-install.ps1','recover-install.ps1'), @('windows_common.ps1','windows_common.ps1'), @('public_update.py','update-helper.py'))) {
        $source = Join-Path $SourceRoot ('pc\' + $pair[0])
        if (-not (Test-Path -LiteralPath $source)) {
            if ($script:ContinueContext.Fixture) { continue }
            throw "Missing recovery file: $($pair[0])"
        }
        $target = Join-Path $script:ContinueContext.Root $pair[1]
        [void](Assert-ContinueSafePath $target $script:ContinueContext.Root)
        $temp = $target + '.new'
        [void](Assert-ContinueSafePath $temp $script:ContinueContext.Root)
        [IO.File]::WriteAllBytes($temp,[IO.File]::ReadAllBytes($source))
        if ([IO.File]::Exists($target)) {
            $previous = $temp + '.previous'
            [void](Assert-ContinueSafePath $previous $script:ContinueContext.Root)
            [IO.File]::Replace($temp,$target,$previous)
            [IO.File]::Delete($previous)
        }
        else { [IO.File]::Move($temp,$target) }
    }
}

function Add-ContinueFixtureOperation([string]$Operation, $Extra = @{}) {
    $state = Get-ContinueFixtureState
    $event = [ordered]@{ operation = $Operation }
    foreach ($key in $Extra.Keys) { $event[$key] = $Extra[$key] }
    $state.operations = @($state.operations) + @([pscustomobject]$event)
    Write-ContinueJson $script:ContinueContext.StatePath $state
}

function Get-ContinueSteamPath {
    if ($script:ContinueContext.Fixture) { $path = $script:ContinueContext.FixtureSteam }
    else {
        # Thin registry wrapper; fixture mode never touches this hive.
        try { $path = (Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam' -Name SteamPath).SteamPath }
        catch { throw 'Steam was not found. Install and open Steam in this Windows account first.' }
    }
    # SteamPath is an installation root, never a cwd-relative path or a game
    # library inferred from libraryfolders.vdf (which can be missing or stale).
    if ($path -isnot [string] -or (-not $script:ContinueContext.Fixture -and $path -notmatch '^[A-Za-z]:[\\/]') -or
        -not (Test-Path -LiteralPath (Join-Path $path 'steam.exe') -PathType Leaf)) {
        throw 'Steam was not found. Install and open Steam in this Windows account first.'
    }
    $absolute = [IO.Path]::GetFullPath($path).TrimEnd('\', '/')
    [void](Assert-ContinueSafePath (Join-Path $absolute 'steam.exe') $absolute)
    return $absolute
}

function Confirm-ContinueChoice([string]$Message, [bool]$DefaultYes, [switch]$NonInteractive) {
    if ($NonInteractive) { return $DefaultYes }
    $suffix = if ($DefaultYes) { '[Y/n]' } else { '[y/N]' }
    $answer = Read-Host "$Message $suffix"
    if ([string]::IsNullOrWhiteSpace($answer)) { return $DefaultYes }
    return $answer.Trim().ToLowerInvariant() -in @('y', 'yes')
}

function Get-ContinueArguments([string]$App) {
    $bootstrap = Join-Path ([IO.Path]::GetDirectoryName($App)) 'bootstrap.py'
    if (Test-Path -LiteralPath $bootstrap -PathType Leaf) { return '"' + $bootstrap + '" run' }
    return '"' + (Join-Path $App 'pc\gamehub_bp.py') + '" run'
}

function Get-ContinueTask {
    if ($script:ContinueContext.Fixture) { return (Get-ContinueFixtureState).task }
    return (Get-ScheduledTask -TaskName $script:ContinueContext.TaskName -TaskPath '\' -ErrorAction SilentlyContinue)
}

function Test-ContinueOwnedTask($Task, $Manifest) {
    if (-not $Task -or -not $Manifest) { return $false }
    $expected = Get-ContinueArguments $script:ContinueContext.App
    $legacy = '"' + (Join-Path $script:ContinueContext.App 'pc\gamehub_bp.py') + '" run'
    if ($script:ContinueContext.Fixture) {
        return ($Task.name -eq $script:ContinueContext.TaskName -and $Task.execute -eq $Manifest.pythonw -and $Task.arguments -in @($expected,$legacy))
    }
    $actions = @($Task.Actions)
    return ($Task.TaskName -eq $script:ContinueContext.TaskName -and $actions.Count -eq 1 -and
        $actions[0].Execute -eq $Manifest.pythonw -and $actions[0].Arguments -in @($expected,$legacy))
}

function Assert-ContinueManifest($Manifest, [switch]$ProfileOnly) {
    if (-not $Manifest) { return }
    if ($Manifest.root -ne $script:ContinueContext.Root -or $Manifest.app -ne $script:ContinueContext.App -or
        $Manifest.task_name -ne $script:ContinueContext.TaskName) { throw 'Install manifest contains unexpected paths or task name.' }
    [void](Assert-ContinueSafePath $Manifest.app $script:ContinueContext.Root)
    if ($Manifest.install_id -notmatch '^[a-fA-F0-9]{32}$' -or $Manifest.schema -ne 1 -or
        $Manifest.data -ne $script:ContinueContext.Data -or $Manifest.logs -ne $script:ContinueContext.Logs -or
        $Manifest.python_created -isnot [bool] -or $Manifest.debug_flag_created -isnot [bool]) {
        throw 'Install manifest does not prove ownership of this profile.'
    }
    if ($Manifest.debug_flag_stamp -and $Manifest.debug_flag_stamp -notmatch '^\d{15,19}$') { throw 'Invalid debugging-flag receipt.' }
    if ($Manifest.python_created -and [IO.Path]::GetDirectoryName($Manifest.pythonw) -ne (Join-Path $script:ContinueContext.Root 'python')) {
        throw 'Owned Python must be inside this Continue profile.'
    }
    $steam = if ($ProfileOnly) { $Manifest.steam } else { Get-ContinueSteamPath }
    if (-not $steam -or -not [IO.Path]::IsPathRooted($steam)) { throw 'Invalid recorded Steam location.' }
    # Compare the receipt lexically. Join-Path requires even a disconnected drive to exist.
    if ($Manifest.steam -ne $steam -or $Manifest.debug_flag -ne [IO.Path]::Combine($steam, '.cef-enable-remote-debugging')) {
        throw 'Steam location differs from the recorded installation. Restore the manifest before repairing or removing.'
    }
    if ([IO.Path]::GetFileName($Manifest.pythonw) -ne 'pythonw.exe' -or
        [IO.Path]::GetFileName($Manifest.python_console) -ne 'python.exe' -or
        [IO.Path]::GetDirectoryName($Manifest.pythonw) -ne [IO.Path]::GetDirectoryName($Manifest.python_console)) {
        throw 'Install manifest contains unexpected Python executables.'
    }
    if ($script:ContinueContext.Fixture -and $Manifest.pythonw -ne $script:ContinueContext.FixturePython) {
        throw 'Fixture manifest Python differs from the fake executable.'
    }
}

function Invoke-ContinueCaptured([string]$Executable, [string]$Arguments, [int]$TimeoutSeconds = 15) {
    if ($script:ContinueContext.Fixture) { throw 'Fixture mode must never execute Python or Steam.' }
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = $Executable; $info.Arguments = $Arguments
    $info.UseShellExecute = $false; $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true; $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = New-Object Text.UTF8Encoding $false
    $info.StandardErrorEncoding = New-Object Text.UTF8Encoding $false
    $info.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
    $info.EnvironmentVariables['PYTHONUTF8'] = '1'
    $info.EnvironmentVariables['PYTHON_MANAGER_AUTOMATIC_INSTALL'] = '0'
    $process = New-Object Diagnostics.Process
    $process.StartInfo = $info
    try {
        [void]$process.Start()
        $output = $process.StandardOutput.ReadToEndAsync()
        $errorOutput = $process.StandardError.ReadToEndAsync()
        if (-not $process.WaitForExit($TimeoutSeconds * 1000)) {
            if (-not $process.HasExited) { $process.Kill() }
            if (-not $process.WaitForExit(2000)) { throw "Command did not exit after timeout: $Executable" }
            throw "Command timed out: $Executable"
        }
        # A launcher can exit while its descendants still hold the write ends.
        if (-not [Threading.Tasks.Task]::WaitAll([Threading.Tasks.Task[]]@($output,$errorOutput), 2000)) {
            throw "Command output timed out: $Executable"
        }
        return [pscustomobject]@{ Code = $process.ExitCode; Out = $output.Result; Error = $errorOutput.Result }
    } finally { $process.Dispose() }
}

function Test-ContinueRuntimeOwnership {
    $ctx = $script:ContinueContext
    $owner = Read-ContinueJson $ctx.Manifest
    if (-not $owner) { $recovery = Read-ContinueRecovery; if ($recovery) { $owner = $recovery.owner } }
    if ($owner -and $owner.python_created) { Assert-ContinueManifest $owner; return $true }
    $path = Join-Path $ctx.Root 'python\.continue-runtime-owner.json'
    [void](Assert-ContinueSafePath $path $ctx.Root)
    $receipt = Read-ContinueJson $path
    return [bool]($receipt -and $receipt.schema -eq 1 -and $receipt.root -eq $ctx.Root -and $receipt.runtime -eq 'python')
}

function Test-ContinuePython([string]$Pythonw) {
    if (-not (Test-Path -LiteralPath $Pythonw -PathType Leaf)) { return $null }
    $console = Join-Path ([IO.Path]::GetDirectoryName($Pythonw)) 'python.exe'
    if (-not (Test-Path -LiteralPath $console -PathType Leaf)) { return $null }
    if ($script:ContinueContext.Fixture) {
        if ($Pythonw -ne $script:ContinueContext.FixturePython) { throw 'Only FixturePython can be selected in fixture mode.' }
        return [pscustomobject]@{ Pythonw = $Pythonw; Console = $console; Version = '3.14.8'; Owned = $false }
    }
    try {
        $result = Invoke-ContinueCaptured $console '-X utf8 -I -S -c "import sys; print(''{}.{}.{}''.format(*sys.version_info[:3])); raise SystemExit(sys.version_info < (3, 10))"'
        if ($result.Code -ne 0 -or $result.Out.Trim() -notmatch '^3\.\d+\.\d+$') { return $null }
        $owned = ([IO.Path]::GetDirectoryName($Pythonw) -eq (Join-Path $script:ContinueContext.Root 'python')) -and (Test-ContinueRuntimeOwnership)
        return [pscustomobject]@{ Pythonw = $Pythonw; Console = $console; Version = $result.Out.Trim(); Owned = $owned }
    } catch { return $null }
}

function Get-ContinueArchitecture {
    $native = $env:PROCESSOR_ARCHITEW6432
    if (-not $native) { $native = $env:PROCESSOR_ARCHITECTURE }
    switch ($native.ToUpperInvariant()) {
        'AMD64' { return 'amd64' }
        'ARM64' { return 'arm64' }
        default { throw 'Automatic Python download supports x64 and ARM64 Windows. Install Python 3.10+ with pythonw.exe for other architectures.' }
    }
}

function Assert-ContinueRuntimeHash([string]$Archive, [string]$Expected) {
    if (-not (Test-Path -LiteralPath $Archive -PathType Leaf) -or $Expected -notmatch '^[a-fA-F0-9]{64}$') {
        throw 'Python download failed SHA-256 verification. The downloaded archive will not be used.'
    }
    $sha = [Security.Cryptography.SHA256]::Create()
    $stream = [IO.File]::OpenRead($Archive)
    try {
        $hashBytes = $sha.ComputeHash($stream)
        $actual = ([BitConverter]::ToString($hashBytes)).Replace('-', '').ToLowerInvariant()
    } finally {
        $stream.Dispose()
        $sha.Dispose()
    }
    if ($actual -ne $Expected.ToLowerInvariant()) {
        throw 'Python download failed SHA-256 verification. The downloaded archive will not be used; run setup.cmd again.'
    }
    return $true
}

function Expand-ContinueRuntime([string]$Archive, [string]$Destination) {
    [void](Assert-ContinueSafePath $Destination $script:ContinueContext.Root)
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $zip = [IO.Compression.ZipFile]::OpenRead($Archive)
    try {
        $total = [int64]0
        if ($zip.Entries.Count -gt 250) { throw 'Python archive has too many entries.' }
        foreach ($entry in $zip.Entries) {
            $total += $entry.Length
            if ($total -gt 100MB -or $entry.FullName -match '(^[\\/]|[:<>"|?*\x00-\x1f]|[. ]([\\/]|$)|[\\/]{2}|(^|[\\/])(CON(IN\$|OUT\$)?|PRN|AUX|NUL|COM[0-9\u00b9\u00b2\u00b3]|LPT[0-9\u00b9\u00b2\u00b3]) *(?:[.\\/]|$))') {
                throw 'Unsafe Python archive entry.'
            }
            $target = Join-Path $Destination $entry.FullName
            [void](Assert-ContinueSafePath $target $Destination)
            if ($entry.Name) {
                [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target))
                [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $target, $false)
            } else { [void][IO.Directory]::CreateDirectory($target) }
        }
    } finally { $zip.Dispose() }
}

function Install-ContinueRuntimeCandidate([string]$Stage) {
    $ctx = $script:ContinueContext
    [void](Assert-ContinueSafePath $Stage $ctx.Root)
    if ([IO.Path]::GetFileName($Stage) -notmatch '^python-stage-[a-f0-9]{32}$') { throw 'Invalid runtime stage.' }
    $destination = Join-Path $ctx.Root 'python'
    [void](Assert-ContinueSafePath $destination $ctx.Root)
    if ((Test-Path -LiteralPath $destination) -and -not (Test-ContinueRuntimeOwnership)) {
        throw 'Existing Python folder is not owned by Continue; it was preserved.'
    }
    if (-not (Test-ContinuePython (Join-Path $Stage 'pythonw.exe'))) { throw 'Verified candidate could not start; old runtime was preserved.' }
    $backup = Join-Path $ctx.Root ('python-backup-' + [guid]::NewGuid().ToString('N'))
    [void](Assert-ContinueSafePath $backup $ctx.Root)
    $movedOld = $false; $movedNew = $false
    $owner = Read-ContinueJson $ctx.Manifest
    if (-not $owner) { $recovery = Read-ContinueRecovery; if ($recovery) { $owner = $recovery.owner } }
    $wasRunning = $owner -and @(Get-ContinueService $owner).Count -gt 0
    try {
        # A verified replacement is ready. Release mapped runtime files only
        # through the already validated installation's service/task.
        if ($wasRunning) {
            try { Stop-ContinueService $owner } catch { Stop-ContinueTask $owner }
            Stop-ContinueTask $owner
            $deadline = [DateTime]::UtcNow.AddSeconds(5)
            while (@(Get-ContinueService $owner).Count -gt 0 -and [DateTime]::UtcNow -lt $deadline) { Start-Sleep -Milliseconds 200 }
            if (@(Get-ContinueService $owner).Count -gt 0) { throw 'Owned runtime is still in use; previous files were preserved.' }
        }
        Write-ContinueJson (Join-Path $Stage '.continue-runtime-owner.json') @{ schema=1; root=$ctx.Root; runtime='python' }
        if (Test-Path -LiteralPath $destination) { [IO.Directory]::Move($destination, $backup); $movedOld = $true }
        [IO.Directory]::Move($Stage, $destination); $movedNew = $true
        $candidate = Test-ContinuePython (Join-Path $destination 'pythonw.exe')
        if (-not $candidate) { throw 'Replacement Python could not start; previous runtime restored.' }
        $candidate.Owned = $true
    } catch {
        $failure = $_
        if ($movedNew) { Remove-ContinuePath $destination }
        if ($movedOld) { [IO.Directory]::Move($backup, $destination) }
        if ($wasRunning) {
            try { Start-ContinueTask $owner } catch { Write-Warning 'Previous runtime restored but service restart failed; run setup.cmd and pc\diagnose.ps1.' }
        }
        throw $failure
    }
    if ($movedOld) { Remove-ContinuePath $backup }
    return $candidate
}

function Install-ContinueEmbeddedPython([string]$SourceRoot) {
    if ($script:ContinueContext.Fixture) { throw 'Runtime download is forbidden in fixture mode.' }
    $metadata = Read-ContinueJson (Join-Path $SourceRoot 'pc\python_runtime.json')
    $architecture = Get-ContinueArchitecture
    $artifact = $metadata.architectures.PSObject.Properties[$architecture].Value
    $uri = [uri]$artifact.url
    if ($uri.Scheme -ne 'https' -or $uri.Host -notin @('www.python.org', 'python.org') -or
        -not $uri.IsDefaultPort -or $uri.UserInfo -or $artifact.sha256 -notmatch '^[a-f0-9]{64}$') {
        throw 'Python runtime metadata does not contain an official pinned download.'
    }
    [void][IO.Directory]::CreateDirectory($script:ContinueContext.Root)
    $archive = Join-Path $script:ContinueContext.Root ('python-download-' + [guid]::NewGuid().ToString('N') + '.zip')
    $stage = Join-Path $script:ContinueContext.Root ('python-stage-' + [guid]::NewGuid().ToString('N'))
    $destination = Join-Path $script:ContinueContext.Root 'python'
    try {
        Write-Host "This PC has no Python 3.10 or newer. Downloading the small official package, Python $($metadata.version) ($architecture), from python.org into the folder of Continue?."
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        try { Invoke-WebRequest -Uri $uri -OutFile $archive -UseBasicParsing -TimeoutSec 120 -MaximumRedirection 0 }
        catch { throw 'Python download failed. Check your internet connection and run setup.cmd again. No system Python was changed.' }
        [void](Assert-ContinueRuntimeHash $archive $artifact.sha256)
        [void][IO.Directory]::CreateDirectory($stage)
        Expand-ContinueRuntime $archive $stage
        $pythonw = Join-Path $stage 'pythonw.exe'
        foreach ($name in @('python.exe', 'pythonw.exe')) {
            $signature = Get-AuthenticodeSignature -LiteralPath (Join-Path $stage $name)
            if ($signature.Status -ne 'Valid' -or $signature.SignerCertificate.Subject -notmatch 'Python Software Foundation') {
                throw 'Downloaded Python executable did not pass Windows publisher signature verification.'
            }
        }
        # Keep isolated stdlib behavior; no site-packages, PATH or registry changes.
        $pth = @(Get-ChildItem -LiteralPath $stage -Filter 'python*._pth')
        if ($pth.Count -ne 1) { throw 'Python archive is missing its isolated path configuration.' }
        $stdlibZip = @(Get-ChildItem -LiteralPath $stage -Filter 'python*.zip')[0].Name
        [IO.File]::WriteAllText($pth[0].FullName, "$stdlibZip`n.`n..\app\pc`n..\app\plugin\GameHubDeck`n", (New-Object Text.UTF8Encoding $false))
        $candidate = Test-ContinuePython $pythonw
        if (-not $candidate) { throw 'Downloaded Python could not start. Antivirus may have quarantined it; check Windows Security.' }
        return (Install-ContinueRuntimeCandidate $stage)
    } finally {
        if (Test-Path -LiteralPath $archive) { Remove-ContinuePath $archive }
        if (Test-Path -LiteralPath $stage) { Remove-ContinuePath $stage }
    }
}

function Find-ContinuePython([string]$SourceRoot) {
    $candidate = if ($script:ContinueContext.Fixture) { Test-ContinuePython $script:ContinueContext.FixturePython }
        else { Test-ContinuePython (Join-Path $script:ContinueContext.Root 'python\pythonw.exe') }
    if ($candidate) { return $candidate }
    # A repair must retain ownership of its runtime instead of silently switching
    # to a system interpreter and orphaning a quarantined Continue Python folder.
    if (Test-ContinueRuntimeOwnership) { return (Install-ContinueEmbeddedPython $SourceRoot) }
    if ($script:ContinueContext.Fixture) { throw 'No fixture Python; external discovery is forbidden.' }
    $launcher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($launcher) {
        try {
            $probe = Invoke-ContinueCaptured $launcher.Source '-3 -X utf8 -I -S -c "import sys; print(sys.executable)"'
            if ($probe.Code -eq 0) {
                $candidate = Test-ContinuePython (Join-Path ([IO.Path]::GetDirectoryName($probe.Out.Trim())) 'pythonw.exe')
                if ($candidate) { return $candidate }
            }
        } catch { }
    }
    foreach ($command in @(Get-Command pythonw.exe -All -ErrorAction SilentlyContinue)) {
        $candidate = Test-ContinuePython $command.Source
        if ($candidate) { return $candidate }
    }
    $patterns = @(
        (Join-Path $script:ContinueContext.Local 'Programs\Python\Python*\pythonw.exe'),
        (Join-Path $script:ContinueContext.Local 'Python\pythoncore-*\pythonw.exe')
    )
    if ($env:ProgramFiles) { $patterns += (Join-Path $env:ProgramFiles 'Python*\pythonw.exe') }
    if ($env:SystemDrive) { $patterns += (Join-Path $env:SystemDrive 'Python*\pythonw.exe') }
    foreach ($pattern in $patterns) {
        foreach ($path in @(Get-Item -Path $pattern -ErrorAction SilentlyContinue | Sort-Object FullName -Descending)) {
            $candidate = Test-ContinuePython $path.FullName
            if ($candidate) { return $candidate }
        }
    }
    return (Install-ContinueEmbeddedPython $SourceRoot)
}

function Get-ContinueService($Manifest, [switch]$DirectOnly) {
    if (-not $Manifest) { return @() }
    if ($script:ContinueContext.Fixture) {
        if ((Get-ContinueFixtureState).service_running) { return @([pscustomobject]@{ ProcessId = 4242 }) }
        return @()
    }
    $exe = [regex]::Escape($Manifest.pythonw)
    $entry = [regex]::Escape((Join-Path $script:ContinueContext.App 'pc\gamehub_bp.py'))
    $bootstrap = [regex]::Escape((Join-Path $script:ContinueContext.Root 'bootstrap.py'))
    $pattern = '^\s*(?:"' + $exe + '"|' + $exe + ')\s+(?:"' + $entry + '"|' + $entry + '|"' + $bootstrap + '"|' + $bootstrap + ')\s+run\s*$'
    if ($DirectOnly) { $pattern = '^\s*(?:"' + $exe + '"|' + $exe + ')\s+(?:"' + $entry + '"|' + $entry + ')\s+run\s*$' }
    return @(Get-CimInstance -ClassName Win32_Process -Filter "Name='pythonw.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -eq $Manifest.pythonw -and $_.CommandLine -match $pattern })
}

function Stop-ContinueService($Manifest, [switch]$DirectOnly) {
    if (-not $Manifest) { return }
    if ($script:ContinueContext.Fixture) {
        Add-ContinueFixtureOperation 'stop_service' @{ entry = (Join-Path $Manifest.app 'pc\gamehub_bp.py'); python = $Manifest.python_console }
        $state = Get-ContinueFixtureState; $state.service_running = $false
        Write-ContinueJson $script:ContinueContext.StatePath $state
        return
    }
    if (@(Get-ContinueService $Manifest -DirectOnly:$DirectOnly).Count -eq 0) { return }
    $command = '"' + (Join-Path $Manifest.app 'pc\gamehub_bp.py') + '" stop'
    $result = Invoke-ContinueCaptured $Manifest.python_console $command 15
    $deadline = (Get-Date).AddSeconds(15)
    while (@(Get-ContinueService $Manifest -DirectOnly:$DirectOnly).Count -gt 0 -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 200 }
    if (@(Get-ContinueService $Manifest -DirectOnly:$DirectOnly).Count -gt 0) {
        # Network workers can outlive the graceful stop. Task ownership is
        # checked again before ending exactly this installation's task tree.
        Write-Host 'Continue network work is still closing; stopping its owned task.'
        if (-not $DirectOnly) { Stop-ContinueTask $Manifest }
        $deadline = (Get-Date).AddSeconds(5)
        while (@(Get-ContinueService $Manifest -DirectOnly:$DirectOnly).Count -gt 0 -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 200 }
    }
    if (@(Get-ContinueService $Manifest -DirectOnly:$DirectOnly).Count -gt 0) { throw 'Continue is still running. Installation was left unchanged.' }
}

function Stop-ContinueInstallTrial($Next, $Old) {
    # Never remove a live trial's files after a failed stop. Preserve the
    # transaction so bootstrap or a later setup can retry from the backup.
    Stop-ContinueService $Next
    $task = Get-ContinueTask
    if (Test-ContinueOwnedTask $task $Next) {
        Stop-ContinueTask $Next
        Unregister-ContinueTask $Next
    } elseif ($task -and -not (Test-ContinueOwnedTask $task $Old)) {
        throw 'Installation rollback found an unrelated task. Recovery files were preserved.'
    }
}

function Stop-ContinueTask($Manifest) {
    $task = Get-ContinueTask
    if (-not $task) { return }
    if (-not (Test-ContinueOwnedTask $task $Manifest)) { throw 'ContinueBigPicture belongs to another installation. It was not stopped.' }
    if ($script:ContinueContext.Fixture) { Add-ContinueFixtureOperation 'stop_task' @{ task_name = $script:ContinueContext.TaskName }; return }
    Stop-ScheduledTask -TaskName $script:ContinueContext.TaskName -TaskPath '\'
}

function Register-ContinueTask($Manifest) {
    if ($script:ContinueContext.Fixture) {
        $state = Get-ContinueFixtureState
        if ($state.PSObject.Properties['fail_register'] -and $state.fail_register) {
            # Failure injection represents the attempted replacement only.  A
            # rollback must still be able to restore the previously owned task.
            $state.fail_register = $false
            Write-ContinueJson $script:ContinueContext.StatePath $state
            throw 'Fixture task registration failed.'
        }
        $state.task = [pscustomobject]@{ name = $script:ContinueContext.TaskName; execute = $Manifest.pythonw
            arguments = (Get-ContinueArguments $Manifest.app); working_directory = $script:ContinueContext.Root
            multiple_instances = 'IgnoreNew'; interval_minutes = 10; at_logon = $true; run_level = 'Limited' }
        Write-ContinueJson $script:ContinueContext.StatePath $state
        Add-ContinueFixtureOperation 'register_task' @{ task_name = $script:ContinueContext.TaskName }
        return
    }
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    $action = New-ScheduledTaskAction -Execute $Manifest.pythonw -Argument (Get-ContinueArguments $Manifest.app) -WorkingDirectory $script:ContinueContext.Root
    $logon = New-ScheduledTaskTrigger -AtLogOn -User $user
    $repeat = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 10)
    $settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
    $principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $script:ContinueContext.TaskName -TaskPath '\' -Action $action -Trigger @($logon, $repeat) -Settings $settings -Principal $principal -Description 'Continue for Steam Big Picture, installed in this user profile.' -Force | Out-Null
}

function Start-ContinueTask($Manifest, [switch]$InstallTrial) {
    if (-not (Test-ContinueOwnedTask (Get-ContinueTask) $Manifest)) { throw 'ContinueBigPicture does not match this installation.' }
    if ($script:ContinueContext.Fixture) {
        $state = Get-ContinueFixtureState
        if ($state.PSObject.Properties['fail_start'] -and $state.fail_start) { throw 'Fixture task launch failed.' }
        $failure = $state.startup_failure
        $state.service_running = $failure -notin @('bind','blocked')
        Write-ContinueJson $script:ContinueContext.StatePath $state
        if ($failure -eq 'bind') {
            Write-ContinueJson (Join-Path $script:ContinueContext.Root 'service-error.json') @{ error='media_port_occupied'; port=8793; at=([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()/1000.0) }
        } elseif ($failure -ne 'blocked') {
            Write-ContinueJson (Join-Path $script:ContinueContext.Root 'service_ready.json') @{ pid=4242; version=$Manifest.version; media_port=8793; at=$(if ($failure -eq 'stale') { 0 } else { [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()/1000.0 }) }
        }
        Add-ContinueFixtureOperation 'start_service' @{ task_name = $script:ContinueContext.TaskName }
        return
    }
    if ($InstallTrial) {
        $entry = Join-Path $Manifest.app 'pc\gamehub_bp.py'
        Start-Process -FilePath $Manifest.pythonw -ArgumentList ('"' + $entry + '" run') -WorkingDirectory $Manifest.root -WindowStyle Hidden | Out-Null
    } else {
        Start-ScheduledTask -TaskName $script:ContinueContext.TaskName -TaskPath '\'
    }
}

function Unregister-ContinueTask($Manifest) {
    $task = Get-ContinueTask
    if (-not $task) { return }
    if (-not (Test-ContinueOwnedTask $task $Manifest)) { throw 'ContinueBigPicture belongs to another installation. It was not removed.' }
    if ($script:ContinueContext.Fixture) {
        $state = Get-ContinueFixtureState; $state.task = $null
        Write-ContinueJson $script:ContinueContext.StatePath $state
        Add-ContinueFixtureOperation 'unregister_task' @{ task_name = $script:ContinueContext.TaskName }
        return
    }
    Unregister-ScheduledTask -TaskName $script:ContinueContext.TaskName -TaskPath '\' -Confirm:$false
}

function Remove-ContinueUpdateArtifacts($Manifest) {
    Remove-ContinueOrphanBackups
    foreach ($folder in @(Get-ChildItem -LiteralPath $script:ContinueContext.Root -Directory -Force)) {
        $kind = if ($folder.Name -eq 'app.prev') { 'backup' } elseif ($folder.Name -match '^self-update-[a-z0-9_-]+$') { 'helper' } else { $null }
        if (-not $kind) { continue }
        try {
            [void](Assert-ContinueSafePath $folder.FullName $script:ContinueContext.Root)
            $path = Join-Path $folder.FullName '.continue-update-owner.json'
            [void](Assert-ContinueSafePath $path $script:ContinueContext.Root)
            if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or (Get-Item -LiteralPath $path -Force).Length -gt 4096) { continue }
            $receipt = Read-ContinueJson $path
            if ($receipt.schema -ne 1 -or $receipt.root -ne $script:ContinueContext.Root -or
                $receipt.install_id -ne $Manifest.install_id -or $receipt.kind -ne $kind -or $receipt.token -notmatch '^[a-f0-9]{32}$') { continue }
        } catch { Write-Host "Unknown update folder preserved: $($folder.Name)."; continue }
        Remove-ContinuePath $folder.FullName
    }
}

function Remove-ContinuePath([string]$Path) {
    [void](Assert-ContinueSafePath $Path $script:ContinueContext.Root)
    if (Test-Path -LiteralPath $Path) {
        foreach ($entry in @(Get-ChildItem -LiteralPath $Path -Force -Recurse -ErrorAction Stop)) {
            [void](Assert-ContinueSafePath $entry.FullName $script:ContinueContext.Root)
        }
        if ($script:ContinueContext.Fixture) {
            $state = Get-ContinueFixtureState
            if ($state.PSObject.Properties['fail_remove'] -and $state.fail_remove -eq $Path) {
                throw 'Fixture cleanup failure; recovery metadata was retained.'
            }
        }
        Remove-Item -LiteralPath $Path -Recurse -Force
    }
}

# The updater uses a nonblocking lock on byte zero of update.lock. Use the same
# Windows byte-range lock; a second lock name would not serialize the lifecycle.
function Enter-ContinueLifecycleLock {
    [void](Assert-ContinueSafePath $script:ContinueContext.Root $script:ContinueContext.Local)
    [void][IO.Directory]::CreateDirectory($script:ContinueContext.Root)
    $path = Join-Path $script:ContinueContext.Root 'update.lock'
    [void](Assert-ContinueSafePath $path $script:ContinueContext.Root)
    $stream = $null
    try {
        $stream = [IO.File]::Open($path, [IO.FileMode]::OpenOrCreate, [IO.FileAccess]::ReadWrite, [IO.FileShare]::ReadWrite)
        $stream.Lock(0, 1)
        if ($stream.Length -eq 0) { $stream.WriteByte(48); $stream.Flush() }
        return $stream
    } catch {
        if ($stream) { $stream.Dispose() }
        throw 'Continue lifecycle lock is busy or unsafe. Wait for the update/installation to finish, then retry. No task or application files were changed.'
    }
}

function Exit-ContinueLifecycleLock($Stream) {
    if ($Stream) { try { $Stream.Unlock(0, 1) } finally { $Stream.Dispose() } }
}

function Read-ContinueRecovery([switch]$ProfileOnly) {
    $path = $script:ContinueContext.Recovery
    [void](Assert-ContinueSafePath $path $script:ContinueContext.Root)
    if (-not (Test-Path -LiteralPath $path)) { return $null }
    if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or (Get-Item -LiteralPath $path).Length -gt 65536) { throw 'Invalid Continue recovery metadata.' }
    $recovery = Read-ContinueJson $path
    if (-not $recovery -or $recovery.schema -ne 1 -or $recovery.state -notin @('cleaning', 'retained', 'pending')) { throw 'Invalid Continue recovery metadata.' }
    Assert-ContinueManifest $recovery.owner -ProfileOnly:$ProfileOnly
    if (-not $recovery.owner) { throw 'Recovery metadata does not prove profile ownership.' }
    return $recovery
}

function New-ContinueRecovery($Manifest, [string]$State, $StartupMovie = $null) {
    # Only ownership and recovery values survive purge, never arbitrary settings,
    # secrets, media, task XML, or an executable recovery command.
    $owner = [ordered]@{}
    foreach ($key in @('schema', 'install_id', 'version', 'root', 'app', 'data', 'logs', 'steam', 'debug_flag',
        'debug_flag_created', 'debug_flag_stamp', 'task_name', 'pythonw', 'python_console', 'python_created', 'mode')) { $owner[$key] = $Manifest.$key }
    return [pscustomobject]@{ schema = 1; state = $State; owner = [pscustomobject]$owner; startup_movie = $StartupMovie }
}

function Get-ContinueStartupRecovery($PreviousRecovery) {
    $path = Join-Path $script:ContinueContext.Root 'startup_movie.json'
    [void](Assert-ContinueSafePath $path $script:ContinueContext.Root)
    if (-not (Test-Path -LiteralPath $path)) {
        return $(if ($PreviousRecovery) { $PreviousRecovery.startup_movie } else { $null })
    }
    if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or (Get-Item -LiteralPath $path).Length -gt 4096) { throw 'Invalid startup-movie recovery record; nothing was purged.' }
    $record = Read-ContinueJson $path
    if ($record.created -isnot [bool] -or $record.sha256 -notmatch '^[a-fA-F0-9]{64}$') { throw 'Invalid startup-movie recovery record; nothing was purged.' }
    $settingsPath = Join-Path $script:ContinueContext.Root 'settings.json'
    [void](Assert-ContinueSafePath $settingsPath $script:ContinueContext.Root)
    $settings = Read-ContinueJson $settingsPath
    $prev = if ($settings -and $settings.PSObject.Properties['startup_movie_prev']) { $settings.startup_movie_prev }
        elseif ($PreviousRecovery -and $PreviousRecovery.startup_movie) { $PreviousRecovery.startup_movie.previous } else { $null }
    if ($prev -and ($prev.id -isnot [string] -or $prev.id -notmatch '^\d{1,20}$' -or $prev.path -isnot [string] -or
        $prev.path.Length -gt 2048 -or $prev.path -match '[\x00-\x1f]' -or $prev.shuffle -isnot [bool])) { throw 'Invalid previous startup-movie choice; settings were preserved for manual recovery.' }
    $cleanPrevious = if ($prev) { [pscustomobject]@{ id = $prev.id; path = $prev.path; shuffle = $prev.shuffle } } else { $null }
    return [pscustomobject]@{ previous = $cleanPrevious; created = $record.created; sha256 = $record.sha256 }
}

function Test-ContinueSharedDebugConsumer {
    if ($script:ContinueContext.Fixture) {
        $state = Get-ContinueFixtureState
        if (-not $state.PSObject.Properties['gamehub_task']) { return $false }
        $task = $state.gamehub_task
        $name = $task.name; $status = $task.state; $execute = $task.execute; $arguments = $task.arguments
    } else {
        $task = Get-ScheduledTask -TaskName 'GameHubBigPicture' -TaskPath '\' -ErrorAction SilentlyContinue
        if (-not $task -or @($task.Actions).Count -ne 1) { return $false }
        $name = $task.TaskName; $status = [string]$task.State; $execute = $task.Actions[0].Execute; $arguments = $task.Actions[0].Arguments
    }
    # Inspect only the known consumer; never stop, launch, or rewrite it. The
    # executable and script must still exist, with an exact service argument.
    if ($name -ne 'GameHubBigPicture' -or $status -ne 'Running' -or
        [IO.Path]::GetFileName($execute) -ne 'pythonw.exe' -or -not (Test-Path -LiteralPath $execute -PathType Leaf)) { return $false }
    if ($arguments -notmatch '^"([^"\r\n]+[\\/]gamehub_bp\.py)" run$') { return $false }
    $entry = $Matches[1]
    return ([IO.Path]::IsPathRooted($entry) -and (Test-Path -LiteralPath $entry -PathType Leaf) -and
        -not $entry.StartsWith($script:ContinueContext.Root + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase))
}

function Copy-ContinueApplication([string]$Source, [string]$Destination) {
    [void](Assert-ContinueSafePath $Destination $script:ContinueContext.Root)
    [void][IO.Directory]::CreateDirectory($Destination)
    foreach ($entry in @(Get-ChildItem -LiteralPath $Source -Force -Recurse)) {
        [void](Assert-ContinueSafePath $entry.FullName $Source)
        $relative = $entry.FullName.Substring($Source.TrimEnd('\', '/').Length).TrimStart('\', '/')
        $target = Join-Path $Destination $relative
        [void](Assert-ContinueSafePath $target $Destination)
        if ($entry.PSIsContainer) { [void][IO.Directory]::CreateDirectory($target) }
        else {
            [void][IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName($target))
            Copy-Item -LiteralPath $entry.FullName -Destination $target
        }
    }
}

function Get-ContinueCacheBytes {
    if (-not (Test-Path -LiteralPath $script:ContinueContext.Data)) { return [int64]0 }
    [void](Assert-ContinueSafePath $script:ContinueContext.Data $script:ContinueContext.Root)
    $sum = [int64]0
    foreach ($file in @(Get-ChildItem -LiteralPath $script:ContinueContext.Data -File -Recurse -Force)) {
        [void](Assert-ContinueSafePath $file.FullName $script:ContinueContext.Root)
        $sum += $file.Length
    }
    return $sum
}

function Test-ContinueSteamRunning([string]$Steam) {
    if ($script:ContinueContext.Fixture) { return [bool](Get-ContinueFixtureState).steam_running }
    $expected = Join-Path $Steam 'steam.exe'
    return (@(Get-CimInstance -ClassName Win32_Process -Filter "Name='steam.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -eq $expected }).Count -gt 0)
}

function Restart-ContinueSteam([string]$Steam) {
    if ($script:ContinueContext.Fixture) { Add-ContinueFixtureOperation 'restart_steam' @{ steam = $Steam }; return }
    $exe = Join-Path $Steam 'steam.exe'
    if (Test-ContinueSteamRunning $Steam) {
        Write-Host 'Asking Steam to close. If a game keeps it open, close the game yourself and start Steam again.'
        Start-Process -FilePath $exe -ArgumentList '-shutdown' -WindowStyle Hidden | Out-Null
        $deadline = (Get-Date).AddSeconds(20)
        while ((Test-ContinueSteamRunning $Steam) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 250 }
        if (Test-ContinueSteamRunning $Steam) { Write-Host 'Steam is still open. Restart it yourself when your games are closed.'; return }
    }
    # The UI needs to be visible when the user has explicitly accepted a restart.
    Start-Process -FilePath $exe | Out-Null
}

function Get-ContinueCdpState {
    if ($script:ContinueContext.Fixture) { return (Get-ContinueFixtureState).cdp }
    $tcp = New-Object Net.Sockets.TcpClient
    try {
        $connect = $tcp.BeginConnect('127.0.0.1', 8080, $null, $null)
        if (-not $connect.AsyncWaitHandle.WaitOne(1000)) { return 'closed' }
        $tcp.EndConnect($connect)
        # A listener is not enough: require a Steam SharedJSContext CDP target.
        try {
            $targets = Invoke-ContinueLoopbackJson 'http://127.0.0.1:8080/json'
            if (@($targets | Where-Object { $_.title -eq 'SharedJSContext' -and $_.webSocketDebuggerUrl -match '^ws://(127\.0\.0\.1|localhost):8080/' }).Count -gt 0) { return 'steam' }
        } catch { }
        return 'other'
    } catch { return 'closed' }
    finally { $tcp.Dispose() }
}

function Invoke-ContinueLoopbackJson([string]$Uri) {
    $url = [uri]$Uri
    if ($url.Scheme -ne 'http' -or $url.Host -notin @('127.0.0.1','localhost','[::1]')) { throw 'Loopback HTTP required.' }
    $request = [Net.HttpWebRequest]::Create($url)
    $request.Proxy = $null
    $request.AllowAutoRedirect = $false
    $request.Timeout = 2000; $request.ReadWriteTimeout = 2000
    $response = $request.GetResponse()
    try {
        $reader = New-Object IO.StreamReader($response.GetResponseStream())
        try {
            $buffer = [char[]]::new(8192)
            $body = [Text.StringBuilder]::new()
            $elapsed = [Diagnostics.Stopwatch]::StartNew()
            while (($count = $reader.Read($buffer, 0, $buffer.Length)) -gt 0) {
                if ($body.Length + $count -gt 2MB -or $elapsed.ElapsedMilliseconds -gt 2000) { throw 'Loopback response limit exceeded.' }
                [void]$body.Append($buffer, 0, $count)
            }
            return ($body.ToString() | ConvertFrom-Json)
        } finally { $reader.Dispose() }
    } finally { $response.Dispose() }
}

function Get-ContinueHealth([int]$Port) {
    if ($script:ContinueContext.Fixture) {
        $state = Get-ContinueFixtureState
        if ($state.PSObject.Properties['media'] -and $state.media -ne 'continue') { return $null }
        if (-not $state.service_running) { return $null }
        if ($state.PSObject.Properties['health']) { return $state.health }
        $manifest = Read-ContinueJson $script:ContinueContext.Manifest
        return [pscustomobject]@{ service='ContinueBigPicture'; pid=4242; version=$manifest.version; injection='waiting_steam' }
    }
    try { return (Invoke-ContinueLoopbackJson "http://127.0.0.1:$Port/__continue_health") } catch { return $null }
}

function Wait-ContinueServiceReady($Manifest, [double]$StartedAt, [int]$TimeoutSeconds = 30) {
    $deadline = [DateTime]::UtcNow.AddSeconds($TimeoutSeconds)
    $reason = 'No fresh readiness record from the installed service.'
    do {
        $ready = Read-ContinueJson (Join-Path $script:ContinueContext.Root 'service_ready.json')
        $processes = @(Get-ContinueService $Manifest)
        if ($ready -and $ready.at -ge $StartedAt -and $ready.version -eq $Manifest.version -and
            $ready.pid -in @($processes | ForEach-Object { $_.ProcessId })) {
            $health = Get-ContinueHealth ([int]$ready.media_port)
            if ($health -and $health.service -eq 'ContinueBigPicture' -and $health.pid -eq $ready.pid -and $health.version -eq $Manifest.version) { return }
            $reason = 'The installed service health endpoint is not answering with its PID and version.'
        } elseif ($processes.Count -eq 0) {
            $reason = 'pythonw did not start or exited; check Windows Security / application blocking and the task log.'
        }
        $errorRecord = Read-ContinueJson (Join-Path $script:ContinueContext.Root 'service-error.json')
        if ($errorRecord -and $errorRecord.at -ge $StartedAt) { $reason = "$($errorRecord.error) (port $($errorRecord.port))." }
        if ($script:ContinueContext.Fixture) { break }
        Start-Sleep -Milliseconds 250
    } while ([DateTime]::UtcNow -lt $deadline)
    throw "Continue? did not start: $reason Run pc\diagnose.ps1 from the unpacked folder."
}

function Get-ContinueMediaState([int]$Port = 8793) {
    if ($script:ContinueContext.Fixture) {
        $state = Get-ContinueFixtureState
        if ($state.PSObject.Properties['media']) { return [string]$state.media }
        return $(if ($state.service_running) { 'continue' } else { 'closed' })
    }
    $tcp = New-Object Net.Sockets.TcpClient
    try {
        $connect = $tcp.BeginConnect('127.0.0.1', $Port, $null, $null)
        if (-not $connect.AsyncWaitHandle.WaitOne(1000)) { return 'closed' }
        $tcp.EndConnect($connect)
        try {
            $health = Get-ContinueHealth $Port
            if ($health.service -eq 'ContinueBigPicture') { return 'continue' }
        } catch { }
        return 'other'
    } catch { return 'closed' }
    finally { $tcp.Dispose() }
}

# Call only under the lifecycle lock. Extraction has not changed app or its
# retained backup; only this exact journal path authorizes stage removal.
function Restore-ContinueUpdateStaging {
    $ctx = $script:ContinueContext
    $path = Join-Path $ctx.Root 'update-journal.json'
    [void](Assert-ContinueSafePath $path $ctx.Root)
    if (-not (Test-Path -LiteralPath $path)) { return }
    if (-not (Test-Path -LiteralPath $path -PathType Leaf) -or (Get-Item -LiteralPath $path -Force).Length -gt 65536) {
        throw 'Invalid update staging journal; files preserved.'
    }
    $journal = Read-ContinueJson $path
    if ($journal.state -ne 'staging') { return }
    $owner = Read-ContinueJson $ctx.Manifest
    Assert-ContinueManifest $owner -ProfileOnly
    if (-not $owner -or $journal.stage -cnotmatch '^app\.next-[a-zA-Z0-9_]+$' -or
        ($journal.backup -cne 'app.prev' -and $journal.backup -cnotmatch '^app\.previous-[a-zA-Z0-9_]+$') -or
        $journal.current -notmatch '^\d+\.\d+\.\d+$' -or $journal.next -notmatch '^\d+\.\d+\.\d+$' -or
        $journal.nonce -cnotmatch '^[a-f0-9]{32}$') { throw 'Invalid update staging journal; files preserved.' }
    $stage = Join-Path $ctx.Root $journal.stage
    [void](Assert-ContinueSafePath $stage $ctx.Root)
    [void](Assert-ContinueSafePath (Join-Path $ctx.Root $journal.backup) $ctx.Root)
    [void](Assert-ContinueSafePath $ctx.App $ctx.Root)
    $markerPath = Join-Path $ctx.App 'RELEASE.json'
    [void](Assert-ContinueSafePath $markerPath $ctx.Root)
    $marker = Read-ContinueJson $markerPath
    if (-not $marker -or $marker.channel -ne 'public' -or $marker.version -ne $journal.current) {
        throw 'Staging recovery found a different application; files preserved.'
    }
    if ((Test-Path -LiteralPath $stage) -and -not (Test-Path -LiteralPath $stage -PathType Container)) {
        throw 'Update staging path is not a directory; files preserved.'
    }
    Remove-ContinuePath $stage
    Remove-ContinuePath $path
}
