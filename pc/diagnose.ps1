<#
.SYNOPSIS
    Strictly read-only, privacy-redacted Windows diagnostic tool for Continue? (Big Picture).
.DESCRIPTION
    Collects environment, Python, Steam, CEF port (127.0.0.1:8080), media port (127.0.0.1:8793),
    scheduled task, dual-service, proxy, and log-tail diagnostics without modifying any file,
    registry key, scheduled task, Steam config, or process.
    All user profile paths, usernames, hostnames, Steam IDs, LAN IPs, MACs, emails, and tokens
    are scrubbed so the output can be safely pasted into GitHub Issues or Discussions.
#>
[CmdletBinding()]
param(
    [switch]$Json,
    [ValidateRange(0, 50)]
    [int]$LogLines = 15,
    [switch]$DryRun,
    [string]$FixtureStatePath
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-ContinueSafeString($Value, [string]$Fallback = '') {
    if ($null -eq $Value) { return $Fallback }
    return [string]$Value
}

function Build-ContinueRedactionMap($ContextSecrets) {
    $pairs = New-Object System.Collections.Generic.List[object]
    $seen = New-Object 'System.Collections.Generic.HashSet[string]' ([StringComparer]::OrdinalIgnoreCase)

    $addEntry = {
        param([string]$Raw, [string]$Replacement, [bool]$IsPath)
        if ([string]::IsNullOrWhiteSpace($Raw)) { return }
        $trimmed = $Raw.Trim().TrimEnd('\', '/')
        if ($trimmed.Length -lt 2) { return }
        $variants = @($trimmed)
        if ($IsPath) {
            $variants += $trimmed.Replace('\', '/')
            $variants += $trimmed.Replace('/', '\')
            try { $variants += [Uri]::EscapeDataString($trimmed) } catch { }
        }
        foreach ($v in $variants) {
            if ($v.Length -ge 2 -and $seen.Add($v)) {
                $pat = if ($IsPath) { [regex]::Escape($v) } else { '(?<![\p{L}\p{N}_])' + [regex]::Escape($v) + '(?![\p{L}\p{N}_])' }
                $pairs.Add([pscustomobject]@{ Pattern = $pat; Length = $v.Length; Replacement = $Replacement })
            }
        }
    }

    if ($ContextSecrets) {
        & $addEntry (Get-ContinueSafeString $ContextSecrets.local_appdata) '<LOCALAPPDATA>' $true
        & $addEntry (Get-ContinueSafeString $ContextSecrets.roaming_appdata) '<APPDATA>' $true
        & $addEntry (Get-ContinueSafeString $ContextSecrets.temp_dir) '<TEMP>' $true
        & $addEntry (Get-ContinueSafeString $ContextSecrets.steam_path) '<STEAM>' $true
        & $addEntry (Get-ContinueSafeString $ContextSecrets.user_profile) '<USERPROFILE>' $true
        & $addEntry (Get-ContinueSafeString $ContextSecrets.username) '<USER>' $false
        & $addEntry (Get-ContinueSafeString $ContextSecrets.computer_name) '<HOST>' $false
    }

    return ,(@($pairs.ToArray() | Sort-Object -Property Length -Descending))
}

function Protect-ContinueDiagnosticText {
    param(
        [AllowNull()]
        [string]$Text,
        [array]$RedactionMap = @()
    )
    if ([string]::IsNullOrEmpty($Text)) { return '' }
    $out = $Text

    foreach ($entry in $RedactionMap) {
        $out = [regex]::Replace($out, $entry.Pattern, $entry.Replacement, [Text.RegularExpressions.RegexOptions]::IgnoreCase)
    }

    # Consume complete quoted paths first, including punctuation in directory
    # names. Keep their quotes so serialized JSON remains parseable.
    $pathRoots = @(
        @{ Pattern = '\\{2,4}[\p{L}\p{N}_.-]+[\\/]'; Value = '<UNC_PATH>' },
        @{ Pattern = '[A-Za-z]:[\\/]'; Value = '<WIN_PATH>' },
        @{ Pattern = '/home/(?!deck/|steamuser/|<)'; Value = '/home/<USER>/' },
        @{ Pattern = '/(?:mnt|media|run/media)/(?!<)'; Value = '<MOUNT_PATH>' }
    )
    foreach ($root in $pathRoots) {
        $out = [regex]::Replace($out, '(?<=")' + $root.Pattern + '[^"\r\n]*(?=")', $root.Value)
        $out = [regex]::Replace($out, '(?<='')' + $root.Pattern + '(?:[^''\r\n]|''(?=[\p{L}\p{N}_]))*(?='')', $root.Value)
    }
    # Spaces and internal apostrophes belong to paths. Stop at a quote, a
    # structural delimiter, or the next diagnostic key, rather than at a space.
    $tail = '(?:(?!\s+[A-Za-z_][A-Za-z0-9_-]*\s*[:=])[^\r\n"''<>|,;)\]}]|''(?=[\p{L}\p{N}_]))*'
    $out = [regex]::Replace($out, '(?<![A-Za-z0-9_:>\\])\\{2,4}[\p{L}\p{N}_.-]+[\\/]' + $tail, '<UNC_PATH>')
    $out = [regex]::Replace($out, '(?<![A-Za-z0-9_])[A-Za-z]:[\\/]' + $tail, '<WIN_PATH>')
    $out = [regex]::Replace($out, '/home/(?!deck/|steamuser/|<)' + $tail, '/home/<USER>/')
    $out = [regex]::Replace($out, '/(?:mnt|media|run/media)/(?!<)' + $tail, '<MOUNT_PATH>')
    # Match identifiers only with game/save context. Hex digests and UUIDs are
    # not normalized Tekken IDs; an explicit ID field is stronger evidence.
    $formattedId = '(?<![A-Za-z0-9-])[A-Za-z0-9]{4}(?:-[A-Za-z0-9]{4}){2}(?![A-Za-z0-9-])'
    $normalId = '(?<![A-Za-z0-9-])(?![A-Fa-f0-9]{12}\b)(?=[A-Za-z0-9]{0,11}[0-9]|(?-i:[A-Z]{12})\b)[A-Za-z0-9]{12}(?![A-Za-z0-9-])'
    $out = [regex]::Replace($out, '(?im)^.*\b(?:tekken(?:[_ -]?id)?|save)\b.*$', {
        param($line)
        $value = [regex]::Replace($line.Value, $formattedId, '<TEKKEN_ID>')
        if ($line.Value -match '(?i)\btekken(?:[_ -]?id)?\b') { $value = [regex]::Replace($value, $normalId, '<TEKKEN_ID>') }
        return $value
    })
    $out = [regex]::Replace($out, '(?i)(\btekken[_ -]?id\b["'']?\s*[:=]\s*["'']?)[A-Za-z0-9]{12}\b', '$1<TEKKEN_ID>')
    # Scrub SteamID64 and relative Steam userdata account IDs
    $out = [regex]::Replace($out, '\b7656119\d{10}\b', '<STEAM_ID>')
    $out = [regex]::Replace($out, '(?i)\buserdata([\\/])\d{6,10}\b', 'userdata$1<STEAM_ACCOUNT>')
    # Scrub private LAN IPv4 addresses (preserve 127.0.0.1 loopback)
    $out = [regex]::Replace($out, '\b(?:192\.168\.\d{1,3}\.\d{1,3}|10\.\d{1,3}\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3})\b', '<LAN_IP>')
    # Scrub MAC addresses
    $out = [regex]::Replace($out, '\b[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}\b', '<MAC>')
    # Consume complete HTTP credentials before generic key/value redaction.
    $out = [regex]::Replace($out, '(?i)(\b(?:Bearer|Basic)\s+)[A-Za-z0-9._~+/=-]+', '$1<REDACTED>')
    # Keep quoted values quoted so a diagnostic JSON document remains valid.
    $out = [regex]::Replace($out, '\b(?:github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{20,}|\d{8,10}:[A-Za-z0-9_-]{30,})\b', '<REDACTED_TOKEN>')
    $secretKey = '(?i)(\b(?:token|nonce|api[_-]?key|secret|password|authorization)\b"?\s*[:=]\s*)'
    $out = [regex]::Replace($out, $secretKey + '"[^"\r\n]*"', '$1"<REDACTED>"')
    $out = [regex]::Replace($out, $secretKey + '''[^''\r\n]*''', '$1''<REDACTED>''')
    $out = [regex]::Replace($out, $secretKey + '[^\s"''`,;}\]]+', '$1<REDACTED>')
    # Scrub email addresses
    $out = [regex]::Replace($out, '\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b', '<EMAIL>')

    return $out
}

function Test-ContinueRedactionClean([string]$Text, $ContextSecrets) {
    $issues = New-Object System.Collections.Generic.List[string]
    if ([regex]::IsMatch($Text, '(?<![A-Za-z0-9_])[A-Za-z]:[\\/]')) { $issues.Add('drive-path') }
    if ([regex]::IsMatch($Text, '(?<![A-Za-z0-9_:>\\])\\{2,4}[\p{L}\p{N}_.-]+[\\/]')) { $issues.Add('unc-path') }
    if ([regex]::IsMatch($Text, '/home/(?!deck/|steamuser/|<)[^/\r\n"<>]+/')) { $issues.Add('home-path') }
    if ([regex]::IsMatch($Text, '/(?:mnt|media|run/media)/(?!<)[^\s"<>]+')) { $issues.Add('mount-path') }
    if ([regex]::IsMatch($Text, '<(?:WIN_PATH|UNC_PATH)>[^\\/\r\n"<>]*[\p{L}\p{N}_][\\/]') -or
        [regex]::IsMatch($Text, '/home/<USER>/[^\r\n"<>]*[^\s/][^\r\n"<>]*/')) { $issues.Add('path-tail') }
    $formattedId = '(?<![A-Za-z0-9-])[A-Za-z0-9]{4}(?:-[A-Za-z0-9]{4}){2}(?![A-Za-z0-9-])'
    $normalId = '(?<![A-Za-z0-9-])(?![A-Fa-f0-9]{12}\b)(?=[A-Za-z0-9]{0,11}[0-9]|(?-i:[A-Z]{12})\b)[A-Za-z0-9]{12}(?![A-Za-z0-9-])'
    if ([regex]::IsMatch($Text, '(?im)^(?=[^\r\n]*\b(?:tekken(?:[_ -]?id)?|save)\b)[^\r\n]*' + $formattedId) -or
        [regex]::IsMatch($Text, '(?im)^(?=[^\r\n]*\btekken(?:[_ -]?id)?\b)[^\r\n]*' + $normalId) -or
        [regex]::IsMatch($Text, '(?i)\btekken[_ -]?id\b["'']?\s*[:=]\s*["'']?[A-Za-z0-9]{12}\b')) { $issues.Add('tekken-id') }
    if ([regex]::IsMatch($Text, '\b7656119\d{10}\b')) { $issues.Add('steam-id') }
    if ([regex]::IsMatch($Text, '(?i)\buserdata[\\/]\d{6,10}\b')) { $issues.Add('steam-account') }
    if ([regex]::IsMatch($Text, '\b(?:192\.168|10\.|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b')) { $issues.Add('lan-ip') }
    if ([regex]::IsMatch($Text, '\b[0-9A-Fa-f]{2}(?:[:-][0-9A-Fa-f]{2}){5}\b')) { $issues.Add('mac-address') }
    if ([regex]::IsMatch($Text, '\b(?:github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{16,}|AIza[A-Za-z0-9_-]{20,}|\d{8,10}:[A-Za-z0-9_-]{30,})\b')) { $issues.Add('token') }
    if ([regex]::IsMatch($Text, '(?i)\b(?:Bearer|Basic)\s+[A-Za-z0-9._~+/=-]+')) { $issues.Add('authorization') }
    if ([regex]::IsMatch($Text, '(?i)\bauthorization\b"?\s*[:=]\s*<REDACTED>\s+[A-Za-z0-9._~+/=-]+')) { $issues.Add('authorization-tail') }
    if ([regex]::IsMatch($Text, '\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b')) { $issues.Add('email') }
    if ($ContextSecrets) {
        foreach ($field in @('username', 'computer_name')) {
            $val = Get-ContinueSafeString $ContextSecrets.$field
            if ($val.Length -ge 3) {
                $pat = '(?<![\p{L}\p{N}_])' + [regex]::Escape($val) + '(?![\p{L}\p{N}_])'
                if ([regex]::IsMatch($Text, $pat, [Text.RegularExpressions.RegexOptions]::IgnoreCase)) {
                    $issues.Add("secret-$field")
                }
            }
        }
    }
    return ,$issues.ToArray()
}

function Read-ContinueJsonReadOnly([string]$Path, [int]$MaxBytes = 131072) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) { return $null }
    try {
        $item = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
        if ($item.Length -gt $MaxBytes) { return $null }
        $raw = [IO.File]::ReadAllText($Path, [Text.Encoding]::UTF8)
        return ($raw | ConvertFrom-Json)
    } catch {
        return $null
    }
}

function Test-ContinueReparsePoint([string]$Path) {
    if ([string]::IsNullOrWhiteSpace($Path) -or -not (Test-Path -LiteralPath $Path)) { return $false }
    try {
        $cursor = [IO.Path]::GetFullPath($Path).TrimEnd('\', '/')
        while ($cursor) {
            if (Test-Path -LiteralPath $cursor) {
                $entry = Get-Item -LiteralPath $cursor -Force -ErrorAction Stop
                if ($entry.Attributes -band [IO.FileAttributes]::ReparsePoint) { return $true }
            }
            $parent = [IO.Path]::GetDirectoryName($cursor)
            if ($parent -eq $cursor) { break }
            $cursor = $parent
        }
    } catch { }
    return $false
}

function Invoke-ContinueLoopbackGet([string]$Url, [int]$TimeoutMs = 2000) {
    # Explicitly bypass WinINET/system HTTP proxies on loopback requests.
    try {
        $req = [Net.HttpWebRequest]::Create($Url)
        $req.Method = 'GET'
        $req.Proxy = $null
        $req.AllowAutoRedirect = $false
        $req.Timeout = $TimeoutMs
        $req.ReadWriteTimeout = $TimeoutMs
        $resp = $req.GetResponse()
        try {
            $reader = New-Object IO.StreamReader($resp.GetResponseStream(), [Text.Encoding]::UTF8)
            try {
                if ([int]$resp.StatusCode -ne 200) { throw 'Unexpected loopback status.' }
                $buffer = [char[]]::new(8192)
                $body = [Text.StringBuilder]::new()
                $elapsed = [Diagnostics.Stopwatch]::StartNew()
                while (($count = $reader.Read($buffer, 0, $buffer.Length)) -gt 0) {
                    if ($body.Length + $count -gt 2MB -or $elapsed.ElapsedMilliseconds -gt $TimeoutMs) { throw 'Loopback response limit exceeded.' }
                    [void]$body.Append($buffer, 0, $count)
                }
                return [pscustomobject]@{ Ok = $true; StatusCode = [int]$resp.StatusCode; Body = $body.ToString() }
            } finally { $reader.Dispose() }
        } finally { $resp.Close() }
    } catch {
        return [pscustomobject]@{ Ok = $false; StatusCode = 0; Body = '' }
    }
}

function Test-ContinueLoopbackTcp([int]$Port, [int]$TimeoutMs = 1000) {
    $tcp = New-Object Net.Sockets.TcpClient
    try {
        $ar = $tcp.BeginConnect('127.0.0.1', $Port, $null, $null)
        if (-not $ar.AsyncWaitHandle.WaitOne($TimeoutMs)) { return $false }
        $tcp.EndConnect($ar)
        return $true
    } catch {
        return $false
    } finally {
        $tcp.Dispose()
    }
}

$script:ContinueNetstatCache = $null

function Get-ContinuePortOwnerName([int]$Port) {
    # Returns process basename only (never path, command line, or user).
    # Uses a single cached read-only netstat snapshot instead of slow WMI/CIM Get-NetTCPConnection.
    try {
        if ($null -eq $script:ContinueNetstatCache) {
            $map = @{}
            foreach ($line in @(& netstat.exe -ano -p tcp 2>$null)) {
                if ($line -match '^\s*TCP\s+\S+:(\d+)\s+\S+\s+LISTENING\s+(\d+)\s*$') {
                    $p = [int]$Matches[1]
                    $pidVal = [int]$Matches[2]
                    if (-not $map.ContainsKey($p)) {
                        $map[$p] = New-Object System.Collections.Generic.List[int]
                    }
                    if (-not $map[$p].Contains($pidVal)) {
                        $map[$p].Add($pidVal)
                    }
                }
            }
            $script:ContinueNetstatCache = $map
        }
        if (-not $script:ContinueNetstatCache.ContainsKey($Port)) { return 'none' }
        $names = New-Object System.Collections.Generic.List[string]
        foreach ($owningPid in $script:ContinueNetstatCache[$Port]) {
            if ($owningPid -gt 0) {
                $proc = Get-Process -Id $owningPid -ErrorAction SilentlyContinue
                $name = if ($proc) { [string]$proc.ProcessName } else { 'unknown' }
                if (-not $names.Contains($name)) { $names.Add($name) }
            }
        }
        if ($names.Count -eq 0) { return 'unknown' }
        return ($names -join ',')
    } catch {
        return 'unavailable'
    }
}

function Invoke-ContinuePythonVersionProbe([string]$PythonExe, [string]$ExtraPrefixArgs = '') {
    if ([string]::IsNullOrWhiteSpace($PythonExe) -or -not (Test-Path -LiteralPath $PythonExe -PathType Leaf)) {
        return $null
    }
    $info = New-Object Diagnostics.ProcessStartInfo
    $info.FileName = $PythonExe
    $prefix = if ([string]::IsNullOrWhiteSpace($ExtraPrefixArgs)) { '' } else { "$ExtraPrefixArgs " }
    $info.Arguments = ($prefix + '-I -S -X utf8 -c "import sys; print(''{}.{}.{}''.format(*sys.version_info[:3]))"')
    $info.UseShellExecute = $false
    $info.CreateNoWindow = $true
    $info.RedirectStandardOutput = $true
    $info.RedirectStandardError = $true
    $info.StandardOutputEncoding = [Text.Encoding]::UTF8
    $info.StandardErrorEncoding = [Text.Encoding]::UTF8
    $info.EnvironmentVariables['PYTHON_MANAGER_AUTOMATIC_INSTALL'] = '0'
    $proc = New-Object Diagnostics.Process
    $proc.StartInfo = $info
    try {
        [void]$proc.Start()
        $outTask = $proc.StandardOutput.ReadToEndAsync()
        $errTask = $proc.StandardError.ReadToEndAsync()
        if (-not $proc.WaitForExit(5000)) {
            # Only the probe we started belongs to this diagnostic. Reap it
            # before disposing redirected streams and the process handle.
            if (-not $proc.HasExited) { $proc.Kill() }
            if ($proc.WaitForExit(2000)) { $proc.WaitForExit() }
            return $null
        }
        if (-not [Threading.Tasks.Task]::WaitAll([Threading.Tasks.Task[]]@($outTask,$errTask), 2000)) { return $null }
        $ver = $outTask.Result.Trim()
        if ($proc.ExitCode -eq 0 -and $ver -match '^3\.\d+\.\d+$') {
            return $ver
        }
        return $null
    } catch {
        return $null
    } finally {
        $proc.Dispose()
    }
}

function Test-ContinueVersionAtLeast310([string]$Version) {
    if ($Version -notmatch '^(\d+)\.(\d+)\.(\d+)$') { return $false }
    $maj = [int]$Matches[1]
    $min = [int]$Matches[2]
    return ($maj -gt 3 -or ($maj -eq 3 -and $min -ge 10))
}

function Get-ContinueLiveSnapshot([int]$TailLines) {
    $userProfile = Get-ContinueSafeString $env:USERPROFILE
    $localAppData = Get-ContinueSafeString $env:LOCALAPPDATA
    $roamingAppData = Get-ContinueSafeString $env:APPDATA
    $tempDir = Get-ContinueSafeString $env:TEMP
    $username = Get-ContinueSafeString $env:USERNAME
    $computerName = Get-ContinueSafeString $env:COMPUTERNAME

    $continueRoot = if ($localAppData) { Join-Path $localAppData 'Continue' } else { '' }
    $steamPath = ''
    try {
        $reg = Get-ItemProperty -LiteralPath 'HKCU:\Software\Valve\Steam' -Name SteamPath -ErrorAction Stop
        if ($reg.SteamPath) { $steamPath = [IO.Path]::GetFullPath([string]$reg.SteamPath).TrimEnd('\', '/') }
    } catch { }

    $secrets = [pscustomobject]@{
        user_profile = $userProfile
        local_appdata = $localAppData
        roaming_appdata = $roamingAppData
        temp_dir = $tempDir
        steam_path = $steamPath
        username = $username
        computer_name = $computerName
    }

    # Environment & path hygiene
    $arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { Get-ContinueSafeString $env:PROCESSOR_ARCHITECTURE 'unknown' }
    $ansiCp = [Text.Encoding]::Default.CodePage
    $outCp = try { [Console]::OutputEncoding.CodePage } catch { 0 }
    $envInfo = [ordered]@{
        os_version = [Environment]::OSVersion.VersionString
        architecture = $arch.ToLowerInvariant()
        ps_version = $PSVersionTable.PSVersion.ToString()
        ps_edition = Get-ContinueSafeString $PSVersionTable.PSEdition 'Desktop'
        ansi_codepage = $ansiCp
        console_output_codepage = $outCp
        profile_has_spaces = ($userProfile -match '\s')
        profile_has_non_ascii = ($userProfile -match '[^\x00-\x7F]')
        profile_has_apostrophe = ($userProfile -match "'")
        localappdata_reparse_point = (Test-ContinueReparsePoint $localAppData)
        steam_reparse_point = (Test-ContinueReparsePoint $steamPath)
    }

    # Proxy configuration (read-only HKCU)
    $proxyEnabled = $false
    $proxyBypassLoopback = $true
    try {
        $inet = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction Stop
        if ($inet.PSObject.Properties['ProxyEnable'] -and [int]$inet.ProxyEnable -eq 1) {
            $proxyEnabled = $true
            $override = if ($inet.PSObject.Properties['ProxyOverride']) { [string]$inet.ProxyOverride } else { '' }
            $proxyBypassLoopback = ($override -match '(?i)(?:^|;)(?:127\.0\.0\.1|localhost|<local>)(?:$|;)')
        }
    } catch { }

    # Python checks
    $embeddedPy = if ($continueRoot) { Join-Path $continueRoot 'python\python.exe' } else { '' }
    $embeddedVer = Invoke-ContinuePythonVersionProbe $embeddedPy
    $pyCandidates = New-Object System.Collections.Generic.List[object]
    $storeStubDetected = $false

    if ($embeddedVer) {
        $pyCandidates.Add([pscustomobject]@{ source = 'continue_embedded'; version = $embeddedVer; meets_3_10 = (Test-ContinueVersionAtLeast310 $embeddedVer) })
    }
    $pyLauncher = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($pyLauncher) {
        $pyVer = Invoke-ContinuePythonVersionProbe $pyLauncher.Source '-3'
        if ($pyVer) {
            $pyCandidates.Add([pscustomobject]@{ source = 'py_launcher'; version = $pyVer; meets_3_10 = (Test-ContinueVersionAtLeast310 $pyVer) })
        }
    }
    foreach ($cmd in @(Get-Command python.exe -All -ErrorAction SilentlyContinue)) {
        $srcPath = Get-ContinueSafeString $cmd.Source
        if ($srcPath -match '(?i)\\Microsoft\\WindowsApps\\python\.exe$') {
            $storeStubDetected = $true
            continue
        }
        $v = Invoke-ContinuePythonVersionProbe $srcPath
        if ($v) {
            $hasPyw = Test-Path -LiteralPath (Join-Path ([IO.Path]::GetDirectoryName($srcPath)) 'pythonw.exe') -PathType Leaf
            $pyCandidates.Add([pscustomobject]@{ source = 'path_python'; version = $v; has_pythonw = $hasPyw; meets_3_10 = (Test-ContinueVersionAtLeast310 $v) })
            break
        }
    }

    # Installation metadata (never read or expose token/nonce)
    $manifest = if ($continueRoot) { Read-ContinueJsonReadOnly (Join-Path $continueRoot 'install.json') } else { $null }
    $ready = if ($continueRoot) { Read-ContinueJsonReadOnly (Join-Path $continueRoot 'service_ready.json') } else { $null }
    $svcErr = if ($continueRoot) { Read-ContinueJsonReadOnly (Join-Path $continueRoot 'service-error.json') } else { $null }
    $injected = if ($continueRoot) { Read-ContinueJsonReadOnly (Join-Path $continueRoot 'injected.json') } else { $null }

    $mode = if ($manifest -and $manifest.PSObject.Properties['mode'] -and $manifest.mode) { [string]$manifest.mode } else { 'full' }
    $controlPort = 8793
    if ($mode -eq 'owner-theme' -and $ready -and $ready.PSObject.Properties['media_port'] -and [int]$ready.media_port -ge 1024 -and [int]$ready.media_port -le 65535) {
        $controlPort = [int]$ready.media_port
    }

    $cacheBytes = [int64]0
    $dataDir = if ($continueRoot) { Join-Path $continueRoot 'data' } else { '' }
    if ($dataDir -and (Test-Path -LiteralPath $dataDir -PathType Container)) {
        try {
            foreach ($f in @(Get-ChildItem -LiteralPath $dataDir -File -Recurse -Force -ErrorAction SilentlyContinue)) {
                $cacheBytes += $f.Length
            }
        } catch { }
    }

    $installInfo = [ordered]@{
        manifest_present = [bool]$manifest
        version = if ($manifest -and $manifest.PSObject.Properties['version']) { [string]$manifest.version } else { 'none' }
        mode = $mode
        python_created = if ($manifest -and $manifest.PSObject.Properties['python_created']) { [bool]$manifest.python_created } else { $false }
        debug_flag_created = if ($manifest -and $manifest.PSObject.Properties['debug_flag_created']) { [bool]$manifest.debug_flag_created } else { $false }
        service_ready_present = [bool]$ready
        service_error = if ($svcErr -and $svcErr.PSObject.Properties['error']) { [string]$svcErr.error } else { 'none' }
        injected_version = if ($injected -and $injected.PSObject.Properties['ver']) { [string]$injected.ver } else { 'none' }
        pending_install_transaction = ($continueRoot -and (Test-Path -LiteralPath (Join-Path $continueRoot 'install-transaction.json')))
        pending_update_journal = ($continueRoot -and (Test-Path -LiteralPath (Join-Path $continueRoot 'update-journal.json')))
        uninstall_recovery_present = ($continueRoot -and (Test-Path -LiteralPath (Join-Path $continueRoot 'uninstall-recovery.json')))
        cache_mib = [math]::Round($cacheBytes / 1MB, 2)
    }

    # Steam & flag state
    $steamRunning = @(Get-Process -Name 'steam' -ErrorAction SilentlyContinue).Count -gt 0
    $flagState = 'missing'
    if ($steamPath) {
        $flagPath = Join-Path $steamPath '.cef-enable-remote-debugging'
        if (Test-Path -LiteralPath $flagPath -PathType Leaf) {
            $len = (Get-Item -LiteralPath $flagPath -Force).Length
            $flagState = if ($len -eq 0) { 'present_empty' } else { 'present_nonempty' }
        } elseif (Test-Path -LiteralPath $flagPath) {
            $flagState = 'present_not_file'
        }
    }
    $steamInfo = [ordered]@{
        registry_found = (-not [string]::IsNullOrWhiteSpace($steamPath))
        steam_running = $steamRunning
        debug_flag = $flagState
        system_proxy_enabled = $proxyEnabled
        proxy_bypasses_loopback = $proxyBypassLoopback
    }

    # CEF port 127.0.0.1:8080
    $cdpTcp = Test-ContinueLoopbackTcp 8080 400
    $cdpState = 'closed'
    $cdpSharedCtx = $false
    $cdpTargetCount = 0
    if ($cdpTcp) {
        $cdpState = 'other'
        $resp = Invoke-ContinueLoopbackGet 'http://127.0.0.1:8080/json' 2000
        if ($resp.Ok -and $resp.Body) {
            try {
                $targets = @($resp.Body | ConvertFrom-Json)
                $cdpTargetCount = $targets.Count
                $shared = @($targets | Where-Object { $_.title -eq 'SharedJSContext' -and $_.webSocketDebuggerUrl -match '^ws://(127\.0\.0\.1|localhost):8080/' })
                if ($shared.Count -gt 0) {
                    $cdpState = 'steam'
                    $cdpSharedCtx = $true
                }
            } catch { }
        }
    }
    $cdpOwner = if ($cdpTcp) { Get-ContinuePortOwnerName 8080 } else { 'none' }

    # Media/control port 127.0.0.1:<controlPort>
    $mediaTcp = Test-ContinueLoopbackTcp $controlPort 400
    $mediaState = 'closed'
    $mediaVersion = 'none'
    if ($mediaTcp) {
        $mediaState = 'other'
        $resp = Invoke-ContinueLoopbackGet "http://127.0.0.1:$controlPort/__continue_health" 2000
        if ($resp.Ok -and $resp.Body) {
            try {
                $health = $resp.Body | ConvertFrom-Json
                if ($health.service -eq 'ContinueBigPicture') {
                    $mediaState = 'continue'
                    $mediaVersion = Get-ContinueSafeString $health.version 'unknown'
                }
            } catch { }
        }
    }
    $mediaOwner = if ($mediaTcp) { Get-ContinuePortOwnerName $controlPort } else { 'none' }

    $portsInfo = [ordered]@{
        cdp_port = 8080
        cdp_tcp_open = $cdpTcp
        cdp_state = $cdpState
        cdp_shared_js_context = $cdpSharedCtx
        cdp_target_count = $cdpTargetCount
        cdp_listener_process = $cdpOwner
        media_port = $controlPort
        media_tcp_open = $mediaTcp
        media_state = $mediaState
        media_service_version = $mediaVersion
        media_listener_process = $mediaOwner
    }

    # Scheduled tasks & dual-service detection
    $contTask = Get-ScheduledTask -TaskName 'ContinueBigPicture' -TaskPath '\' -ErrorAction SilentlyContinue
    $contTaskInfo = if ($contTask) { Get-ScheduledTaskInfo -TaskName 'ContinueBigPicture' -TaskPath '\' -ErrorAction SilentlyContinue } else { $null }
    $taskMatches = $false
    if ($contTask -and $manifest -and @($contTask.Actions).Count -eq 1) {
        $act = $contTask.Actions[0]
        $taskMatches = ($act.Execute -eq $manifest.pythonw)
    }
    $ghTask = Get-ScheduledTask -TaskName 'GameHubBigPicture' -TaskPath '\' -ErrorAction SilentlyContinue
    $ghState = if ($ghTask) { [string]$ghTask.State } else { 'absent' }
    $contState = if ($contTask) { [string]$contTask.State } else { 'absent' }
    $dualConflict = ($ghTask -and $contTask -and $mode -eq 'full' -and $ghState -in @('Running', 'Ready'))

    $tasksInfo = [ordered]@{
        continue_task_exists = [bool]$contTask
        continue_task_state = $contState
        continue_task_matches_manifest = $taskMatches
        continue_last_result = if ($contTaskInfo) { ('0x{0:X8}' -f $contTaskInfo.LastTaskResult) } else { 'none' }
        gamehub_task_exists = [bool]$ghTask
        gamehub_task_state = $ghState
        dual_service_conflict_risk = [bool]$dualConflict
    }

    # Log tail (raw lines; redacted later by Protect-ContinueDiagnosticText)
    $logFileName = 'none'
    $rawLogTail = @()
    $logsDir = if ($continueRoot) { Join-Path $continueRoot 'logs' } else { '' }
    if ($TailLines -gt 0 -and $logsDir -and (Test-Path -LiteralPath $logsDir -PathType Container)) {
        $latest = Get-ChildItem -LiteralPath $logsDir -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
        if ($latest) {
            $logFileName = $latest.Name
            try {
                $rawLogTail = @(Get-Content -LiteralPath $latest.FullName -Tail $TailLines -Encoding UTF8 -ErrorAction SilentlyContinue)
            } catch { }
        }
    }

    $pyCandArray = $pyCandidates.ToArray()
    $pyReady = (@($pyCandArray | Where-Object { $_.meets_3_10 }).Count -gt 0)
    return [pscustomobject]@{
        mode = 'live'
        secrets = $secrets
        environment = $envInfo
        python = [ordered]@{
            candidates = $pyCandArray
            store_alias_stub_seen = $storeStubDetected
            ready = $pyReady
        }
        installation = $installInfo
        steam = $steamInfo
        ports = $portsInfo
        tasks = $tasksInfo
        logs = [ordered]@{
            file_name = $logFileName
            raw_lines = $rawLogTail
        }
    }
}

function Get-ContinueDryRunSnapshot {
    return [pscustomobject]@{
        mode = 'dry-run'
        secrets = [pscustomobject]@{
            user_profile = Get-ContinueSafeString $env:USERPROFILE
            local_appdata = Get-ContinueSafeString $env:LOCALAPPDATA
            roaming_appdata = Get-ContinueSafeString $env:APPDATA
            temp_dir = Get-ContinueSafeString $env:TEMP
            steam_path = ''
            username = Get-ContinueSafeString $env:USERNAME
            computer_name = Get-ContinueSafeString $env:COMPUTERNAME
        }
        environment = [ordered]@{
            os_version = 'dry-run'
            architecture = 'amd64'
            ps_version = $PSVersionTable.PSVersion.ToString()
            ps_edition = Get-ContinueSafeString $PSVersionTable.PSEdition 'Desktop'
            ansi_codepage = [Text.Encoding]::Default.CodePage
            console_output_codepage = 65001
            profile_has_spaces = $false
            profile_has_non_ascii = $false
            profile_has_apostrophe = $false
            localappdata_reparse_point = $false
            steam_reparse_point = $false
        }
        python = [ordered]@{
            candidates = @([ordered]@{ source = 'dry_run_skipped'; version = '0.0.0'; meets_3_10 = $false })
            store_alias_stub_seen = $false
            ready = $false
        }
        installation = [ordered]@{
            manifest_present = $false
            version = 'dry-run'
            mode = 'full'
            python_created = $false
            debug_flag_created = $false
            service_ready_present = $false
            service_error = 'none'
            injected_version = 'none'
            pending_install_transaction = $false
            pending_update_journal = $false
            uninstall_recovery_present = $false
            cache_mib = 0.0
        }
        steam = [ordered]@{
            registry_found = $false
            steam_running = $false
            debug_flag = 'skipped'
            system_proxy_enabled = $false
            proxy_bypasses_loopback = $true
        }
        ports = [ordered]@{
            cdp_port = 8080
            cdp_tcp_open = $false
            cdp_state = 'skipped'
            cdp_shared_js_context = $false
            cdp_target_count = 0
            cdp_listener_process = 'skipped'
            media_port = 8793
            media_tcp_open = $false
            media_state = 'skipped'
            media_service_version = 'none'
            media_listener_process = 'skipped'
        }
        tasks = [ordered]@{
            continue_task_exists = $false
            continue_task_state = 'skipped'
            continue_task_matches_manifest = $false
            continue_last_result = 'none'
            gamehub_task_exists = $false
            gamehub_task_state = 'skipped'
            dual_service_conflict_risk = $false
        }
        logs = [ordered]@{
            file_name = 'none'
            raw_lines = @()
        }
    }
}

function Get-ContinueDiagnosticHints($Snapshot) {
    $hints = New-Object System.Collections.Generic.List[string]
    if ($Snapshot.mode -eq 'dry-run') {
        $hints.Add('Dry-run completed without live OS, registry, process, or socket probes.')
        return @($hints)
    }
    if ($Snapshot.environment.profile_has_apostrophe) {
        $hints.Add('Profile path contains an apostrophe: verify install.ps1 syntax-check compatibility (known v0.1.6 edge case).')
    }
    if ($Snapshot.environment.profile_has_non_ascii) {
        $hints.Add('Profile path contains non-ASCII characters: ensure UTF-8 stdout handling during Python discovery.')
    }
    if ($Snapshot.environment.localappdata_reparse_point -or $Snapshot.environment.steam_reparse_point) {
        $hints.Add('Reparse point detected on LocalAppData or Steam path (e.g. OneDrive/junction): installer Assert-ContinueSafePath may reject linked paths.')
    }
    if ($Snapshot.steam.system_proxy_enabled -and -not $Snapshot.steam.proxy_bypasses_loopback) {
        $hints.Add('System HTTP proxy is enabled without 127.0.0.1 bypass: loopback calls from gamehub_bp.py or status.ps1 may be intercepted.')
    }
    if ($Snapshot.tasks.dual_service_conflict_risk) {
        $hints.Add('Both ContinueBigPicture (full mode) and GameHubBigPicture tasks exist: port 8793 and CEF injection may conflict; use -OwnerThemeOnly or disable the older task.')
    }
    if ($Snapshot.installation.pending_install_transaction -or $Snapshot.installation.pending_update_journal) {
        $hints.Add('Pending install-transaction.json or update-journal.json detected: allow recovery to finish before reinstalling or uninstalling.')
    }
    if (-not $Snapshot.steam.registry_found) {
        $hints.Add('Steam registry path (HKCU\Software\Valve\Steam) not found in this Windows account.')
    } elseif (-not $Snapshot.steam.steam_running) {
        $hints.Add('Steam is not running. Start Steam and open Big Picture.')
    } elseif ($Snapshot.ports.cdp_state -eq 'other') {
        $hints.Add("Port 8080 is occupied by a non-Steam listener ($($Snapshot.ports.cdp_listener_process)). Close it and restart Steam.")
    } elseif ($Snapshot.steam.debug_flag -eq 'missing') {
        $hints.Add('Steam debug flag (.cef-enable-remote-debugging) is missing. Run setup.cmd to repair, then restart Steam.')
    } elseif ($Snapshot.ports.cdp_state -eq 'closed') {
        $hints.Add('Debug flag exists, but 127.0.0.1:8080 is closed. Close games, fully exit Steam, and start Steam again.')
    }
    if ($Snapshot.ports.media_state -eq 'other') {
        $hints.Add("Continue media/control port $($Snapshot.ports.media_port) is occupied by another process ($($Snapshot.ports.media_listener_process)).")
    } elseif ($Snapshot.installation.manifest_present -and $Snapshot.ports.media_state -eq 'closed') {
        $hints.Add('Continue service is not answering on its local control port. Inspect the redacted log tail and rerun setup.cmd to repair.')
    }
    if (-not $Snapshot.python.ready) {
        $hints.Add('No Python 3.10+ interpreter verified yet; setup.cmd will download pinned embedded Python into the Continue profile.')
    }
    if ($hints.Count -eq 0) {
        $hints.Add('All core Windows Big Picture checks look healthy.')
    }
    return ,$hints.ToArray()
}

function Protect-ContinueDiagnosticValue($Value, [array]$RedactionMap = @(), [string]$PropertyName = '') {
    if ($null -eq $Value) { return $null }
    if ($Value -is [string]) {
        if ($PropertyName -match '^(?i:token|nonce|api[_-]?key|secret|password|authorization)$') {
            return '<REDACTED>'
        }
        # Preserve field context for credentials and game IDs stored as bare values.
        $prefix = $PropertyName + '='
        $clean = Protect-ContinueDiagnosticText ($prefix + $Value) $RedactionMap
        if ($clean.StartsWith($prefix)) { return $clean.Substring($prefix.Length) }
        return (Protect-ContinueDiagnosticText $Value $RedactionMap)
    }
    if ($Value -is [System.Collections.IDictionary]) {
        $result = [ordered]@{}
        foreach ($key in $Value.Keys) {
            $result[$key] = Protect-ContinueDiagnosticValue $Value[$key] $RedactionMap ([string]$key)
        }
        return $result
    }
    if ($Value -is [System.Collections.IEnumerable]) {
        $items = @(foreach ($item in $Value) { Protect-ContinueDiagnosticValue $item $RedactionMap $PropertyName })
        return ,$items
    }
    if ($Value -is [pscustomobject]) {
        $result = [ordered]@{}
        foreach ($property in $Value.PSObject.Properties) {
            $result[$property.Name] = Protect-ContinueDiagnosticValue $property.Value $RedactionMap $property.Name
        }
        return [pscustomobject]$result
    }
    return $Value
}

function ConvertTo-ContinueRedactedReport($Snapshot) {
    $map = Build-ContinueRedactionMap $Snapshot.secrets
    $redactedLogs = New-Object System.Collections.Generic.List[string]
    foreach ($line in @($Snapshot.logs.raw_lines)) {
        if ($null -ne $line) {
            $redactedLogs.Add((Protect-ContinueDiagnosticText ([string]$line) $map))
        }
    }
    $hints = Get-ContinueDiagnosticHints $Snapshot
    $redactedHints = New-Object System.Collections.Generic.List[string]
    foreach ($h in @($hints)) {
        if ($null -ne $h) {
            $redactedHints.Add((Protect-ContinueDiagnosticText ([string]$h) $map))
        }
    }

    $report = [ordered]@{
        schema = 1
        tool = 'continue-pc-diagnose'
        run_mode = $Snapshot.mode
        generated_utc = [DateTime]::UtcNow.ToString('yyyy-MM-ddTHH:mm:ssZ')
        read_only = $true
        environment = $Snapshot.environment
        python = $Snapshot.python
        installation = $Snapshot.installation
        steam = $Snapshot.steam
        ports = [ordered]@{
            cdp_port = $Snapshot.ports.cdp_port
            cdp_tcp_open = $Snapshot.ports.cdp_tcp_open
            cdp_state = $Snapshot.ports.cdp_state
            cdp_shared_js_context = $Snapshot.ports.cdp_shared_js_context
            cdp_target_count = $Snapshot.ports.cdp_target_count
            cdp_listener_process = (Protect-ContinueDiagnosticText ([string]$Snapshot.ports.cdp_listener_process) $map)
            media_port = $Snapshot.ports.media_port
            media_tcp_open = $Snapshot.ports.media_tcp_open
            media_state = $Snapshot.ports.media_state
            media_service_version = $Snapshot.ports.media_service_version
            media_listener_process = (Protect-ContinueDiagnosticText ([string]$Snapshot.ports.media_listener_process) $map)
        }
        tasks = $Snapshot.tasks
        logs = [ordered]@{
            file_name = (Protect-ContinueDiagnosticText ([string]$Snapshot.logs.file_name) $map)
            line_count = $redactedLogs.Count
            tail = $redactedLogs.ToArray()
        }
        hints = $redactedHints.ToArray()
    }

    # Redact values before serialization; only ConvertTo-Json owns JSON escaping.
    $cleanReport = Protect-ContinueDiagnosticValue $report $map
    $cleanJson = $cleanReport | ConvertTo-Json -Depth 8
    $leaks = Test-ContinueRedactionClean $cleanJson $Snapshot.secrets
    return [pscustomobject]@{
        Report = ($cleanJson | ConvertFrom-Json)
        Json = $cleanJson
        Leaks = @($leaks)
        RedactionMap = $map
    }
}

function Format-ContinueMarkdownSummary($Report, [AllowEmptyCollection()][array]$Leaks = @()) {
    $sb = New-Object Text.StringBuilder
    [void]$sb.AppendLine('```text')
    [void]$sb.AppendLine('=== Continue? Windows Diagnostic Summary (Read-Only, Redacted) ===')
    [void]$sb.AppendLine("Generated UTC : $($Report.generated_utc) | Mode: $($Report.run_mode)")
    [void]$sb.AppendLine("OS / PS       : $($Report.environment.os_version) ($($Report.environment.architecture)) | PS $($Report.environment.ps_version) $($Report.environment.ps_edition) | CP ANSI=$($Report.environment.ansi_codepage) Out=$($Report.environment.console_output_codepage)")
    [void]$sb.AppendLine("Profile flags : spaces=$($Report.environment.profile_has_spaces) non_ascii=$($Report.environment.profile_has_non_ascii) apostrophe=$($Report.environment.profile_has_apostrophe) localappdata_reparse=$($Report.environment.localappdata_reparse_point) steam_reparse=$($Report.environment.steam_reparse_point)")

    $pyList = @($Report.python.candidates | ForEach-Object { "$($_.source)=$($_.version)" }) -join ', '
    if (-not $pyList) { $pyList = 'none' }
    [void]$sb.AppendLine("Python        : ready=$($Report.python.ready) | candidates=[$pyList] | store_stub=$($Report.python.store_alias_stub_seen)")
    [void]$sb.AppendLine("Installation  : manifest=$($Report.installation.manifest_present) version=$($Report.installation.version) mode=$($Report.installation.mode) cache_mib=$($Report.installation.cache_mib) svc_ready=$($Report.installation.service_ready_present) svc_err=$($Report.installation.service_error) injected=$($Report.installation.injected_version)")
    [void]$sb.AppendLine("Journals      : install_tx=$($Report.installation.pending_install_transaction) update_journal=$($Report.installation.pending_update_journal) uninstall_recovery=$($Report.installation.uninstall_recovery_present)")
    [void]$sb.AppendLine("Steam / Proxy : registry=$($Report.steam.registry_found) running=$($Report.steam.steam_running) debug_flag=$($Report.steam.debug_flag) proxy_enabled=$($Report.steam.system_proxy_enabled) proxy_bypass_loopback=$($Report.steam.proxy_bypasses_loopback)")
    [void]$sb.AppendLine("Port 8080 CDP : tcp=$($Report.ports.cdp_tcp_open) state=$($Report.ports.cdp_state) shared_ctx=$($Report.ports.cdp_shared_js_context) targets=$($Report.ports.cdp_target_count) listener=$($Report.ports.cdp_listener_process)")
    [void]$sb.AppendLine("Port $($Report.ports.media_port) App : tcp=$($Report.ports.media_tcp_open) state=$($Report.ports.media_state) svc_ver=$($Report.ports.media_service_version) listener=$($Report.ports.media_listener_process)")
    [void]$sb.AppendLine("Tasks         : ContinueBigPicture=$($Report.tasks.continue_task_state) (matches=$($Report.tasks.continue_task_matches_manifest), last=$($Report.tasks.continue_last_result)) | GameHubBigPicture=$($Report.tasks.gamehub_task_state) | dual_conflict=$($Report.tasks.dual_service_conflict_risk)")
    [void]$sb.AppendLine('--- Hints ---')
    foreach ($h in @($Report.hints)) {
        [void]$sb.AppendLine("- $h")
    }
    [void]$sb.AppendLine("--- Log Tail ($($Report.logs.file_name), $($Report.logs.line_count) lines, redacted) ---")
    if ($Report.logs.line_count -eq 0) {
        [void]$sb.AppendLine('(no log lines)')
    } else {
        foreach ($line in @($Report.logs.tail)) {
            [void]$sb.AppendLine($line)
        }
    }
    $leakArr = @($Leaks)
    $privacyStatus = if ($leakArr.Count -eq 0) { 'PASS (0 personal patterns detected)' } else { "WARN ($($leakArr -join ', '))" }
    [void]$sb.AppendLine("Privacy check : $privacyStatus")
    [void]$sb.AppendLine('```')
    return $sb.ToString().TrimEnd()
}

try {
    if (-not [string]::IsNullOrWhiteSpace($FixtureStatePath)) {
        $snapshot = Read-ContinueJsonReadOnly $FixtureStatePath 524288
        if (-not $snapshot) { throw 'FixtureStatePath could not be read as JSON.' }
    } elseif ($DryRun) {
        $snapshot = Get-ContinueDryRunSnapshot
    } else {
        $snapshot = Get-ContinueLiveSnapshot $LogLines
    }

    $result = ConvertTo-ContinueRedactedReport $snapshot
    $leakArr = @($result.Leaks)
    if ($Json) {
        Write-Output $result.Json
    } else {
        Write-Output (Format-ContinueMarkdownSummary $result.Report $leakArr)
    }
    if ($leakArr.Count -gt 0) { exit 2 }
    exit 0
} catch {
    $errMsg = Protect-ContinueDiagnosticText ([string]$_.Exception.Message) (Build-ContinueRedactionMap ([pscustomobject]@{
        user_profile = Get-ContinueSafeString $env:USERPROFILE
        local_appdata = Get-ContinueSafeString $env:LOCALAPPDATA
        roaming_appdata = Get-ContinueSafeString $env:APPDATA
        temp_dir = Get-ContinueSafeString $env:TEMP
        steam_path = ''
        username = Get-ContinueSafeString $env:USERNAME
        computer_name = Get-ContinueSafeString $env:COMPUTERNAME
    }))
    [Console]::Error.WriteLine("Continue diagnose error: $errMsg")
    exit 1
}
