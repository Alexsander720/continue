[CmdletBinding()]
param(
    [string]$SourceRoot,
    [switch]$AcceptDebugPort,
    [switch]$DeclineDebugPort,
    [switch]$RestartSteam,
    [switch]$NonInteractive,
    [switch]$OwnerThemeOnly,
    [string]$FixtureProfile,
    [string]$FixtureSteam,
    [string]$FixturePython
)
. (Join-Path $PSScriptRoot 'windows_common.ps1')
$lifecycleLock = $null

try {
    $context = Initialize-ContinueContext $FixtureProfile $FixtureSteam $FixturePython
    if (-not $SourceRoot) { $SourceRoot = [IO.Path]::GetDirectoryName($PSScriptRoot) }
    $SourceRoot = [IO.Path]::GetFullPath($SourceRoot).TrimEnd('\', '/')
    $release = Read-ContinueJson (Join-Path $SourceRoot 'RELEASE.json')
    if (-not $release -or $release.channel -ne 'public' -or $release.platform -ne 'windows' -or
        $release.version -notmatch '^\d+\.\d+\.\d+$' -or
        -not (Test-Path -LiteralPath (Join-Path $SourceRoot 'pc\gamehub_bp.py') -PathType Leaf)) {
        throw 'Only the public PC package with RELEASE.json can be installed. Download and extract the complete Continue PC ZIP.'
    }
    $steam = Get-ContinueSteamPath
    [void](Assert-ContinueSafePath $context.Manifest $context.Root)
    $old = Read-ContinueJson $context.Manifest
    $recovery = Read-ContinueRecovery
    if (-not $old -and $recovery) { $old = $recovery.owner }
    Assert-ContinueManifest $old
    Write-Host 'Continue? adds its card to Steam pages through the local debugging port of Steam, 127.0.0.1:8080.'
    Write-Host 'Other computers cannot reach this port. But while it is on, any program on this PC can use it to control the Steam window.'
    Write-Host ''
    Write-Host 'Setup adds:'
    Write-Host '  - an empty file .cef-enable-remote-debugging in the Steam folder, it switches the port on;'
    Write-Host '  - a task named ContinueBigPicture, it starts Continue? when you sign in to Windows;'
    Write-Host '  - the folder %LOCALAPPDATA%\Continue with the program, its settings and its downloads.'
    Write-Host 'No administrator rights are needed. The uninstaller removes what setup added.'
    Write-Host ''
    if ($DeclineDebugPort -or ($AcceptDebugPort -and $DeclineDebugPort)) { throw 'Nothing was installed: Continue? cannot work without your consent to the debugging port.' }
    if (-not $AcceptDebugPort) {
        if ($NonInteractive -or -not (Confirm-ContinueChoice 'Switch on the debugging port and install Continue?' $false)) { throw 'Nothing was installed: Continue? cannot work without your consent to the debugging port.' }
    }
    $lifecycleLock = Enter-ContinueLifecycleLock
    [void](Restore-ContinueInstallTransaction)
    # Re-read ownership after acquiring the lock; the pre-consent snapshot may
    # have become stale while another installer/updater was finishing.
    $old = Read-ContinueJson $context.Manifest
    $recovery = Read-ContinueRecovery
    if (-not $old -and $recovery) { $old = $recovery.owner }
    Assert-ContinueManifest $old
    if ((Test-Path -LiteralPath $context.App) -and -not $old) { throw 'The folder %LOCALAPPDATA%\Continue\app already exists, but no installation record belongs to it. Move the folder away and run setup again.' }
    $existingTask = Get-ContinueTask
    if ($existingTask -and -not (Test-ContinueOwnedTask $existingTask $old)) { throw 'ContinueBigPicture belongs to another installation. Nothing was changed.' }
    Restore-ContinueUpdateStaging
    if ((Test-Path -LiteralPath (Join-Path $context.Root 'update-journal.json'))) { throw 'An update recovery journal is pending. Recover the update before installing; its rollback files were preserved.' }
    $python = Find-ContinuePython $SourceRoot
    Install-ContinueBootstrap $SourceRoot
    $stage = Join-Path $context.Root ('app-stage-' + [guid]::NewGuid().ToString('N'))
    $backup = Join-Path $context.Root ('app-backup-' + [guid]::NewGuid().ToString('N'))
    $flag = Join-Path $steam '.cef-enable-remote-debugging'
    [void](Assert-ContinueSafePath $flag $steam)
    $flagCreatedNow = $false
    $swapped = $false
    $manifestWritten = $false
    $manifest = $null
    $transactionPath = Join-Path $context.Root 'install-transaction.json'
    $willCreateFlag = -not (Test-Path -LiteralPath $flag)
    $willOwnFlag = $willCreateFlag -or ($old -and $old.debug_flag_created)
    $installId = if ($old) { $old.install_id } else { [guid]::NewGuid().ToString('N') }
    $manifest = [ordered]@{
        schema = 1; install_id = $installId; version = $release.version
        root = $context.Root; app = $context.App; data = $context.Data; logs = $context.Logs
        steam = $steam; debug_flag = $flag; debug_flag_created = [bool]$willOwnFlag
        task_name = $context.TaskName; task_created = $true
        pythonw = $python.Pythonw; python_console = $python.Console; python_version = $python.Version
        python_created = [bool]$python.Owned; debug_port_consent = $true
        installed_utc = [DateTime]::UtcNow.ToString('o')
        mode = $(if ($OwnerThemeOnly -or ($old -and $old.mode -eq 'owner-theme')) { 'owner-theme' } else { 'full' })
    }
    # The receipt and the identity of the empty file precede every side effect.
    # Rename a stamped candidate without overwriting a concurrent consumer's flag.
    $flagStage = '.continue-debug-' + [guid]::NewGuid().ToString('N') + '.tmp'
    $flagStamp = if ($willCreateFlag) { [DateTime]::UtcNow.Ticks.ToString() } else { $old.debug_flag_stamp }
    $manifest['debug_flag_stamp'] = $flagStamp
    $transaction = [ordered]@{schema=1;state='prepared';stage=[IO.Path]::GetFileName($stage);backup=[IO.Path]::GetFileName($backup);old=$old;next=$manifest}
    if ($willCreateFlag) { $transaction['flag_stage'] = $flagStage }
    Write-ContinueJson $transactionPath $transaction
    try {
        Copy-ContinueApplication $SourceRoot $stage
        if (-not $context.Fixture) {
            $entry = Join-Path $stage 'pc\gamehub_bp.py'
            $entryB64 = [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($entry))
            $check = Invoke-ContinueCaptured $python.Console ('-I -S -c "import ast,base64,pathlib; ast.parse(pathlib.Path(base64.b64decode(''' + $entryB64 + ''').decode(''utf-8'')).read_text(encoding=''utf-8''))"')
            if ($check.Code -ne 0) { throw "The package Python service failed syntax validation: $($check.Error)" }
        }
        if ($old) { Stop-ContinueService $old; Stop-ContinueTask $old }
        if (Test-Path -LiteralPath $context.App) {
            [void](Assert-ContinueSafePath $context.App $context.Root)
            [void](Assert-ContinueSafePath $backup $context.Root)
            Move-Item -LiteralPath $context.App -Destination $backup
        }
        [void](Assert-ContinueSafePath $stage $context.Root)
        [void](Assert-ContinueSafePath $context.App $context.Root)
        Move-Item -LiteralPath $stage -Destination $context.App
        $swapped = $true
        foreach ($dir in @($context.Data, $context.Logs)) { [void](Assert-ContinueSafePath $dir $context.Root); [void][IO.Directory]::CreateDirectory($dir) }
        $settings = Join-Path $context.Root 'settings.json'
        if (-not (Test-Path -LiteralPath $settings)) { Write-ContinueJson $settings ([ordered]@{}) }
        if ($recovery -and $recovery.startup_movie -and $recovery.startup_movie.previous) {
            $values = Read-ContinueJson $settings
            if (-not $values.PSObject.Properties['startup_movie_prev']) {
                $values | Add-Member -NotePropertyName 'startup_movie_prev' -NotePropertyValue $recovery.startup_movie.previous
                Write-ContinueJson $settings $values
            }
        }
        if ((Test-Path -LiteralPath $flag) -and -not (Test-Path -LiteralPath $flag -PathType Leaf)) {
            throw 'The Steam debugging-flag path exists but is not a file. It was left unchanged; inspect it before retrying.'
        }
        if ($willCreateFlag) {
            $candidate = Join-Path $steam $flagStage
            [void](Assert-ContinueSafePath $candidate $steam)
            $stream = [IO.File]::Open($candidate, [IO.FileMode]::CreateNew)
            try { $stream.Flush($true) } finally { $stream.Dispose() }
            [IO.File]::SetLastWriteTimeUtc($candidate, [DateTime]::new([long]$flagStamp, [DateTimeKind]::Utc))
            try { [IO.File]::Move($candidate, $flag); $flagCreatedNow = $true }
            catch [IO.IOException] { if (-not (Test-Path -LiteralPath $flag -PathType Leaf)) { throw } }
        }
        $ownedFlag = $flagCreatedNow -or ($old -and $old.debug_flag_created)
        Remove-ContinueInstallFlagStage ([pscustomobject]$transaction)
        $manifest.debug_flag_created = [bool]$ownedFlag
        if (-not $flagCreatedNow) { $manifest.debug_flag_stamp = $old.debug_flag_stamp }
        $transaction['next'] = $manifest
        Write-ContinueJson $transactionPath $transaction
        Write-ContinueJson $context.Manifest $manifest
        $manifestWritten = $true
        Register-ContinueTask ([pscustomobject]$manifest)
        $transaction.state = 'started'
        Write-ContinueJson $transactionPath $transaction
        # Clear stale health/error records; only this start can satisfy readiness.
        Remove-ContinuePath (Join-Path $context.Root 'service_ready.json')
        Remove-ContinuePath (Join-Path $context.Root 'service-error.json')
        $startedAt = [DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds()/1000.0
        # Start the owned entry directly: bootstrap recovery requires our lifecycle
        # lock. Keep the journal and previous app durable until fresh health passes.
        Start-ContinueTask ([pscustomobject]$manifest) -InstallTrial
        try { Wait-ContinueServiceReady ([pscustomobject]$manifest) $startedAt }
        catch {
            if ($old) { throw "$($_.Exception.Message) The previous version was restored." }
            throw
        }
        $transaction.state = 'committed'
        Write-ContinueJson $transactionPath $transaction
        Remove-ContinuePath $transactionPath
        Remove-ContinueOrphanBackups
        if ($recovery -and -not $recovery.startup_movie) { Remove-ContinuePath $context.Recovery }
    } catch {
        $failure = $_
        if ($transaction.state -eq 'committed') { throw $failure }
        if ($manifestWritten) {
            try { Stop-ContinueService ([pscustomobject]$manifest); Stop-ContinueTask ([pscustomobject]$manifest); Unregister-ContinueTask ([pscustomobject]$manifest) } catch { }
        }
        if ($swapped -and (Test-Path -LiteralPath $context.App)) { Remove-ContinuePath $context.App }
        if (Test-Path -LiteralPath $backup) { [void](Assert-ContinueSafePath $backup $context.Root); [void](Assert-ContinueSafePath $context.App $context.Root); Move-Item -LiteralPath $backup -Destination $context.App }
        if ($old) {
            Write-ContinueJson $context.Manifest $old
            try { Register-ContinueTask $old; Start-ContinueTask $old } catch { Write-Warning 'Previous app files were restored, but Continue could not be restarted. Run setup.cmd to repair.' }
        } elseif ($manifestWritten) { Remove-ContinuePath $context.Manifest }
        if ($flagCreatedNow) { Remove-ContinueOwnedDebugFlag ([pscustomobject]$manifest) }
        Remove-ContinueInstallFlagStage ([pscustomobject]$transaction)
        Remove-ContinuePath $transactionPath
        throw $failure
    } finally { if (Test-Path -LiteralPath $stage) { Remove-ContinuePath $stage } }
    # Recovery/bootstrap can now acquire the lock, even if a prompt stays open.
    Exit-ContinueLifecycleLock $lifecycleLock
    $lifecycleLock = $null
    Write-Host "Continue? $($release.version) is installed. It works in the background, without a window."
    Write-Host 'Steam has to restart once. After that Continue? is on game pages, in Big Picture and in the ordinary window.'
    if ($RestartSteam -or (Confirm-ContinueChoice 'Restart Steam now? Close your games first.' $false -NonInteractive:$NonInteractive)) { Restart-ContinueSteam $steam }
    else { Write-Host 'Restart Steam yourself when your games are closed: Steam > Exit, then start it again.' }
    Write-Host 'Next steps'
    Write-Host '1. After Steam restarts, open any game page. Cards work right away without an extra account.'
    Write-Host '2. In Big Picture, open Continue? in the Steam menu or use ... on a game page.'
    Write-Host '   In the ordinary Steam window, click the small button on the game banner > All settings.'
    Write-Host '3. Smooth start of a game, Automatic music and Community readers stay off until you enable them.'
    Write-Host '   Profile sync runs only when you choose a file or a temporary Wi-Fi transfer.'
    Write-Host 'To check status or uninstall, run the corresponding command in PowerShell.'
    Write-Host '  powershell -NoProfile -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\Continue\app\pc\status.ps1"'
    Write-Host '  powershell -NoProfile -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\Continue\app\pc\uninstall.ps1"'
    exit 0
} catch {
    [Console]::Error.WriteLine('Continue installation: ' + $_.Exception.Message)
    exit 1
} finally { Exit-ContinueLifecycleLock $lifecycleLock }
