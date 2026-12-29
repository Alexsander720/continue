#requires -Version 5.1
using namespace System.Windows.Forms
using namespace System.Drawing

[CmdletBinding()]
param(
    [string]$Lang = [System.Globalization.CultureInfo]::CurrentUICulture.TwoLetterISOLanguageName,
    [switch]$SelfTest
)
$ErrorActionPreference = 'Stop'

# The child scripts own all system discovery and installation logic. In particular,
# NonInteractive alone would consent to deleting data on uninstall.
$actions = @{
    Install   = @{ File = 'install.ps1';   Flags = @('-AcceptDebugPort', '-NonInteractive') }
    Status    = @{ File = 'status.ps1';    Flags = @('-Json', '-NonInteractive') }
    Diagnose  = @{ File = 'diagnose.ps1';  Flags = @() }
    Uninstall = @{ File = 'uninstall.ps1'; Flags = @('-KeepData', '-NonInteractive') }
}

$strings = @{
    en = @{
        Title = 'Setup and management'
        Helper = 'Helper'
        Port = 'Debug port 8080'
        Installed = 'Installed'
        Missing = 'Not installed'
        Running = 'Running'
        Stopped = 'Stopped'
        Open = 'Open in Steam'
        Closed = 'Closed'
        Other = 'Other listener'
        Unknown = 'Unavailable'
        Checking = 'Checking status…'
        MissingSteam = 'Open Steam in this Windows account, then check status again.'
        MovedSteam = 'The Steam folder has changed. Check the installation before running setup again.'
        NeedInstall = 'Continue? is not installed. Choose Install / Update to get started.'
        StartSteam = 'Start Steam and open a game page.'
        MediaBusy = 'Another program is using port 8793. Close it and run setup again.'
        DebugBusy = 'Port 8080 is busy or Steam returned an unexpected response. Check the port and restart Steam.'
        NeedFlag = 'The Steam debug flag is missing. Run setup again, then restart Steam.'
        NeedRestart = 'Steam has not opened the debug port. Close your games and restart Steam.'
        NeedTask = 'The startup task is missing. Run setup again.'
        NeedHelper = 'Continue? is stopped. Run setup again. If it stops again, check the log.'
        OwnerOffline = 'Continue? is not responding. Keep your personal card service running and run setup again.'
        Offline = 'Continue? is not responding. Run setup again or check Diagnostics.'
        Waiting = 'Waiting for Steam. Open a game page. If nothing changes, check Diagnostics.'
        OwnerReady = 'Continue? is working alongside your personal card service. Open Big Picture.'
        Ready = 'Continue? is working. Open a game page in Steam or Big Picture.'
        Safe = 'No admin rights needed. Your Steam games and saves stay untouched.'
        Options = 'Smooth start, music and the community list stay off until you turn them on in Steam.'
        Install = 'Install / Update'
        Status = 'Check status'
        Diagnose = 'Diagnostics'
        Uninstall = 'Uninstall'
        Guide = 'Open guide'
        Copy = 'Copy log'
        Copied = 'Copied!'
        Log = 'Activity log'
        Working = 'Working…'
        Done = 'Done'
        Failed = 'Failed. Check the log.'
        Wait = 'Please wait for the current operation to finish before closing Setup.'
        Consent = "Enable Steam's local debugging port (127.0.0.1:8080) and install or update Continue? Any program on this PC can use the port to control Steam.`n`nSetup adds a debug flag in Steam, files under %LOCALAPPDATA%\Continue and a sign-in task.`n`nAfter installation finishes, close your games and restart Steam yourself."
        Remove = 'Remove Continue? Your Steam games, saves, Continue? settings and downloads will stay. Restart Steam yourself after closing your games.'
        Movie = 'Removed. Check your Steam startup movie.'
        Privacy = 'Privacy warning. Review before sharing.'
    }
    uk = @{
        Title = 'Встановлення й керування'
        Helper = 'Помічник'
        Port = 'Порт налагодження 8080'
        Installed = 'Встановлено'
        Missing = 'Не встановлено'
        Running = 'Працює'
        Stopped = 'Зупинено'
        Open = 'Відкрито в Steam'
        Closed = 'Закрито'
        Other = 'Інший процес'
        Unknown = 'Немає даних'
        Checking = 'Перевіряємо стан…'
        MissingSteam = 'Відкрий Steam у цьому обліковому записі Windows і перевір стан ще раз.'
        MovedSteam = 'Папка Steam змінилася. Перевір встановлення перед повторним запуском інсталятора.'
        NeedInstall = 'Continue? не встановлено. Натисни «Встановити / Оновити».'
        StartSteam = 'Запусти Steam і відкрий сторінку гри.'
        MediaBusy = 'Порт 8793 зайнятий іншою програмою. Закрий її й повтори встановлення.'
        DebugBusy = 'Порт 8080 зайнятий або Steam відповів неочікувано. Перевір порт і перезапусти Steam.'
        NeedFlag = 'Немає файлу налагодження Steam. Повтори встановлення й перезапусти Steam.'
        NeedRestart = 'Steam ще не відкрив порт налагодження. Закрий ігри й перезапусти Steam.'
        NeedTask = 'Немає завдання для автозапуску. Повтори встановлення.'
        NeedHelper = 'Continue? не працює. Повтори встановлення. Якщо це не допоможе, перевір журнал.'
        OwnerOffline = 'Continue? не відповідає. Залиш особисту службу карток увімкненою й повтори встановлення.'
        Offline = 'Continue? не відповідає. Повтори встановлення або запусти діагностику.'
        Waiting = 'Чекаємо на Steam. Відкрий сторінку гри. Якщо нічого не зміниться, запусти діагностику.'
        OwnerReady = 'Continue? працює разом з особистою службою карток. Відкрий Big Picture.'
        Ready = 'Continue? працює. Відкрий сторінку гри у Steam або Big Picture.'
        Safe = 'Права адміністратора не потрібні. Твої ігри в Steam і збереження залишаться без змін.'
        Options = 'Плавний запуск, музика й список спільноти вимкнені, доки ти не ввімкнеш їх у Steam.'
        Install = 'Встановити / Оновити'
        Status = 'Перевірити стан'
        Diagnose = 'Діагностика'
        Uninstall = 'Видалити'
        Guide = 'Інструкція'
        Copy = 'Копіювати журнал'
        Copied = 'Скопійовано!'
        Log = 'Журнал дій'
        Working = 'Зачекай…'
        Done = 'Готово'
        Failed = 'Помилка. Перевір журнал.'
        Wait = 'Зачекай, доки завершиться операція, і тоді закрий вікно.'
        Consent = "Увімкнути локальний порт налагодження Steam (127.0.0.1:8080) і встановити чи оновити Continue? Будь-яка програма на цьому ПК зможе керувати Steam через цей порт.`n`nІнсталятор додасть файл налагодження в Steam, файли в %LOCALAPPDATA%\Continue і завдання для запуску під час входу.`n`nПісля завершення встановлення закрий ігри й перезапусти Steam самостійно."
        Remove = 'Видалити Continue? Твої ігри в Steam, збереження, налаштування й завантаження Continue? залишаться. Закрий ігри й перезапусти Steam самостійно.'
        Movie = 'Видалено. Перевір заставку Steam.'
        Privacy = 'Перевір особисті дані перед публікацією.'
    }
    ru = @{
        Title = 'Установка и управление'
        Helper = 'Помощник'
        Port = 'Порт отладки 8080'
        Installed = 'Установлено'
        Missing = 'Не установлено'
        Running = 'Работает'
        Stopped = 'Остановлен'
        Open = 'Открыт в Steam'
        Closed = 'Закрыт'
        Other = 'Другой процесс'
        Unknown = 'Нет данных'
        Checking = 'Проверяем статус…'
        MissingSteam = 'Открой Steam в этой учётной записи Windows и проверь статус ещё раз.'
        MovedSteam = 'Папка Steam изменилась. Проверь установку перед повторным запуском установщика.'
        NeedInstall = 'Continue? не установлено. Нажми «Установить / Обновить».'
        StartSteam = 'Запусти Steam и открой страницу игры.'
        MediaBusy = 'Порт 8793 занят другой программой. Закрой её и повтори установку.'
        DebugBusy = 'Порт 8080 занят или Steam ответил неожиданно. Проверь порт и перезапусти Steam.'
        NeedFlag = 'Нет файла отладки Steam. Повтори установку и перезапусти Steam.'
        NeedRestart = 'Steam ещё не открыл порт отладки. Закрой игры и перезапусти Steam.'
        NeedTask = 'Нет задания для автозапуска. Повтори установку.'
        NeedHelper = 'Continue? не работает. Повтори установку. Если это не поможет, проверь журнал.'
        OwnerOffline = 'Continue? не отвечает. Оставь личную службу карточек включённой и повтори установку.'
        Offline = 'Continue? не отвечает. Повтори установку или запусти диагностику.'
        Waiting = 'Ждём Steam. Открой страницу игры. Если ничего не изменится, запусти диагностику.'
        OwnerReady = 'Continue? работает вместе с личной службой карточек. Открой Big Picture.'
        Ready = 'Continue? работает. Открой страницу игры в Steam или Big Picture.'
        Safe = 'Права администратора не нужны. Твои игры в Steam и сохранения останутся без изменений.'
        Options = 'Плавный запуск, музыка и список сообщества выключены, пока ты не включишь их в Steam.'
        Install = 'Установить / Обновить'
        Status = 'Проверить статус'
        Diagnose = 'Диагностика'
        Uninstall = 'Удалить'
        Guide = 'Инструкция'
        Copy = 'Копировать журнал'
        Copied = 'Скопировано!'
        Log = 'Журнал'
        Working = 'Подожди…'
        Done = 'Готово'
        Failed = 'Ошибка. Проверь журнал.'
        Wait = 'Дождись завершения операции, потом закрой окно.'
        Consent = "Включить локальный порт отладки Steam (127.0.0.1:8080) и установить или обновить Continue? Любая программа на этом ПК сможет управлять Steam через этот порт.`n`nУстановщик добавит файл отладки в Steam, файлы в %LOCALAPPDATA%\Continue и задание для запуска при входе.`n`nПосле завершения установки закрой игры и перезапусти Steam самостоятельно."
        Remove = 'Удалить Continue? Твои игры в Steam, сохранения, настройки и загрузки Continue? останутся. Закрой игры и перезапусти Steam самостоятельно.'
        Movie = 'Удалено. Проверь заставку Steam.'
        Privacy = 'Проверь данные перед публикацией.'
    }
}
if (-not $strings.ContainsKey($Lang)) { $Lang = 'en' }

function Get-Guide {
    $suffix = if ($Lang -eq 'en') { '' } else { ".$Lang" }
    $root = [IO.Path]::GetDirectoryName($PSScriptRoot)
    foreach ($page in @("install-pc$suffix", "pc-first-start$suffix", 'install-pc', 'pc-first-start')) {
        $path = Join-Path $root "docs\$page.md"
        if ([IO.File]::Exists($path)) { return $path }
    }
    return "https://github.com/Alexsander720/continue/blob/main/docs/install-pc$suffix.md"
}

function New-SetupControl($name, $kind, $size, $background, $foreground, $bold = $false) {
    $control = switch ($kind) {
        'button' {
            $button = [Button]::new()
            $button.FlatStyle = 'Flat'
            $button.FlatAppearance.BorderSize = 0
            $button.FlatAppearance.MouseOverBackColor = if ($name -eq 'Install') { $lightBlue } else { $hover }
            $button.Cursor = [Cursors]::Hand
            $button
        }
        'log' {
            $box = [TextBox]::new()
            $box.Multiline = $true
            $box.ReadOnly = $true
            # Reflowing a long unbroken child line on every append can take
            # seconds per tick in the native Windows edit control.
            $box.WordWrap = $false
            $box.ScrollBars = 'Both'
            $box.BorderStyle = 'None'
            $box.MaxLength = 0
            $box
        }
        default {
            $label = [Label]::new()
            $label.TextAlign = if ($kind -eq 'badge') { 'MiddleCenter' } else { 'MiddleLeft' }
            $label
        }
    }
    $control.Name = $name
    $control.BackColor = $background
    $control.ForeColor = $foreground
    if ($kind -ne 'log') { $control.UseMnemonic = $false }
    $face = if ($kind -eq 'log') { 'Consolas' } elseif ($bold) { 'Segoe UI Semibold' } else { 'Segoe UI' }
    $control.Font = [Font]::new($face, $size * $scale, [FontStyle]::Regular, [GraphicsUnit]::Pixel)
    $ui[$name] = $control
    $panel.Controls.Add($control)
}

function Set-Box($name, $x, $y, $width, $height) {
    # Round shared edges only once (two adjacent rows must meet at 125%).
    $left = [int]($x*$scale)
    $top = [int]($y*$scale)
    $ui[$name].SetBounds($left, $top, [int](($x+$width)*$scale)-$left, [int](($y+$height)*$scale)-$top)
}

# Logical pixels at 96 dpi. The scrollable canvas also accommodates small work
# areas. Only the log and horizontal spacing expand when the window grows.
function Update-Layout {
    $w = [Math]::Max(816, [int]($form.ClientSize.Width / $scale))
    $h = [Math]::Max(466, [int]($form.ClientSize.Height / $scale))
    $panel.SuspendLayout()
    $panel.Size = [Size]::new([int]($w*$scale), [int]($h*$scale))
    Set-Box Brand 24 12 165 50
    Set-Box Title 196 18 ($w-412) 42
    $x = $w-176
    foreach ($code in 'en','uk','ru') {
        Set-Box $code $x 21 48 34
        $x += 52
    }
    $column = [Math]::Floor(($w-48)/4)
    $x = 24
    foreach ($key in 'Product','Helper','Steam','Port') {
        Set-Box $key $x 78 ($column-3) 36
        Set-Box "Value$key" $x 114 ($column-3) 44
        $x += $column
    }
    Set-Box Rule 24 179 3 48
    Set-Box Safe 40 176 ($w-64) 26
    Set-Box Options 40 202 ($w-64) 26
    $unit = [Math]::Floor(($w-78)/4)
    $x = 24
    foreach ($key in 'Install','Status','Diagnose','Uninstall') {
        $width = switch ($key) { Install { $unit+48 } Uninstall { $unit-48 } default { $unit } }
        Set-Box $key $x 248 $width 48
        $x += $width+10
    }
    Set-Box Hint 24 298 ($w-48) 24
    Set-Box Log 24 324 138 38
    Set-Box Indicator 166 324 ($w-512) 38
    Set-Box Guide ($w-338) 324 126 38
    Set-Box Copy ($w-204) 324 180 38
    Set-Box Output 24 366 ($w-48) ($h-390)
    $panel.ResumeLayout()
}

function Set-Badge($key, $message, $ok, $suffix = '') {
    $badge = $ui["Value$key"]
    $badge.Text = $strings[$Lang][$message] + $suffix
    $badge.ForeColor = if ($ok) { $green } elseif ($message -eq 'Other') { $amber } else { $ink }
}

# Match status.ps1's priority using its JSON fields, independent of its English hint.
function Get-StatusHintKey {
    if (-not $snapshot) {
        if ($resultKey -eq 'Failed' -and -not $job) { return 'Unknown' }
        return 'Checking'
    }
    if ($snapshot.steam_location -eq 'missing') { return 'MissingSteam' }
    if ($snapshot.steam_location -eq 'moved') { return 'MovedSteam' }
    if (-not $snapshot.installed) { return 'NeedInstall' }
    if (-not $snapshot.steam_running) { return 'StartSteam' }
    if ($snapshot.media -eq 'other' -and $snapshot.mode -eq 'full') { return 'MediaBusy' }
    if ($snapshot.cdp -eq 'other') { return 'DebugBusy' }
    if (-not $snapshot.debug_flag) { return 'NeedFlag' }
    if ($snapshot.cdp -eq 'closed') { return 'NeedRestart' }
    if (-not $snapshot.task_owned) { return 'NeedTask' }
    if (-not $snapshot.service_running) { return 'NeedHelper' }
    if ($snapshot.mode -eq 'owner-theme') {
        if ($snapshot.media -ne 'continue') { return 'OwnerOffline' }
        return 'OwnerReady'
    }
    if (-not $snapshot.health_owned) { return 'Offline' }
    if ($snapshot.injection -ne 'injected') { return 'Waiting' }
    return 'Ready'
}

function Update-Text {
    $t = $strings[$Lang]
    $form.Text = "Continue?  /  " + $t.Title
    foreach ($key in 'Title','Helper','Port','Safe','Options','Log','Guide','Copy','Install','Status','Diagnose','Uninstall') {
        $ui[$key].Text = $t[$key]
    }
    foreach ($code in 'en','uk','ru') {
        $ui[$code].BackColor = if ($code -eq $Lang) { $accent } else { $card }
        $ui[$code].FlatAppearance.MouseOverBackColor = if ($code -eq $Lang) { $lightBlue } else { $hover }
        $ui[$code].ForeColor = if ($code -eq $Lang) { $base } else { $ink }
    }
    if ($feedback.Enabled) { $ui.Copy.Text = $t.Copied }
    $ui.Copy.Enabled = ($job.Name -ne 'Diagnose' -and $diagnosticReport -ne '')
    $ui.Hint.Text = $t[(Get-StatusHintKey)]
    foreach ($key in $actions.Keys) { $ui[$key].Enabled = (-not $job -or ($job.Initial -and -not $job.Pending)) }
    $ui.Indicator.Text = if ($job) { $t.Working } elseif ($resultKey) { $t[$resultKey] } else { '' }
    $ui.Indicator.ForeColor = if ($job -or $resultKey -eq 'Done') { $accent } else { $amber }
    if (-not $snapshot) {
        foreach ($key in 'Product','Helper','Steam','Port') { Set-Badge $key Unknown $false }
        return
    }
    if ($snapshot.installed) { Set-Badge Product Installed $true "  v$($snapshot.version)" }
    else { Set-Badge Product Missing $false }
    if ($snapshot.service_running) { Set-Badge Helper Running $true } else { Set-Badge Helper Stopped $false }
    if ($snapshot.steam_running) { Set-Badge Steam Running $true } else { Set-Badge Steam Stopped $false }
    switch ($snapshot.cdp) {
        steam { Set-Badge Port Open $true }
        closed { Set-Badge Port Closed $false }
        other { Set-Badge Port Other $false }
        default { Set-Badge Port Unknown $false }
    }
}

function Write-Log([string]$line, [switch]$Raw) {
    if (-not $Raw) { $line += [Environment]::NewLine }
    $box = $ui.Output
    # Trim in blocks so continuous output doesn't copy the full text every tick.
    if ($box.TextLength + $line.Length -gt 32768) {
        $text = if ($line.Length -ge 24576) { $line } else { $box.Text + $line }
        $box.Text = $text.Substring($text.Length - 24576)
    } else { $box.AppendText($line) }
    $box.SelectionStart = $box.TextLength
    $box.ScrollToCaret()
}

function New-SetupStream($reader, [bool]$isError) {
    $buffer = [char[]]::new(4096)
    return @{ Reader = $reader; Buffer = $buffer; Error = $isError
        Task = $reader.ReadAsync($buffer, 0, $buffer.Length) }
}

function Start-Action([string]$name, [switch]$Refresh, [switch]$Initial) {
    if ($SelfTest) { return }
    if ($job) {
        if ($job.Initial -and -not $Refresh -and -not $job.Pending) {
            $job.Pending = $name
            Update-Text
        }
        return
    }
    $action = $actions[$name]
    if (-not $Refresh) {
        $feedback.Stop()
        $script:resultKey = ''
        # An empty string disables Copy until a complete report is available.
        $script:diagnosticReport = if ($name -eq 'Diagnose') { '' } else { $null }
        $ui.Output.Clear()
        if ($name -ne 'Diagnose') { Write-Log ("--- " + $strings[$Lang][$name] + " ---") }
    }
    $process = [Diagnostics.Process]::new()
    $started = $false
    try {
        $info = $process.StartInfo
        $info.FileName = Join-Path $PSHOME 'powershell.exe'
        $file = Join-Path $PSScriptRoot $action.File
        $info.Arguments = '-NoProfile -ExecutionPolicy Bypass -NonInteractive -File "' + $file + '" ' + ($action.Flags -join ' ')
        $info.UseShellExecute = $false
        # Inherit our UTF-8 console. CreateNoWindow would give PowerShell 5.1
        # the OEM code page even with UTF-8 readers on both redirected pipes.
        $info.RedirectStandardInput = $true
        $info.RedirectStandardOutput = $true
        $info.RedirectStandardError = $true
        $info.StandardOutputEncoding = [Text.Encoding]::UTF8
        $info.StandardErrorEncoding = [Text.Encoding]::UTF8
        $info.EnvironmentVariables['PYTHONIOENCODING'] = 'utf-8'
        $started = $process.Start()
        if (-not $started) { throw "Could not start $($action.File)" }
        $process.StandardInput.Close()
        $script:job = @{
            Name = $name
            Refresh = [bool]$Refresh
            Initial = [bool]$Initial
            Clock = [Diagnostics.Stopwatch]::StartNew()
            Process = $process
            Stdout = [Text.StringBuilder]::new()
            Streams = @(
                New-SetupStream $process.StandardOutput $false
                New-SetupStream $process.StandardError $true
            )
        }
        $timer.Start()
    } catch {
        $message = $_.Exception.Message
        $script:job = $null
        try { $timer.Stop() } catch { Write-Log $_.Exception.Message }
        try {
            if ($started -and -not $process.HasExited) { $process.Kill(); [void]$process.WaitForExit(2000) }
        } catch { Write-Log $_.Exception.Message }
        finally { $process.Dispose() }
        Write-Log $message
        if ($name -eq 'Status') { $script:snapshot = $null }
        $script:resultKey = 'Failed'
    }
    Update-Text
}

function Complete-Action {
    $timer.Stop()
    $name = $job.Name
    $code = if ($job.Incomplete) { 1 } else { $job.Process.ExitCode }
    $job.Process.Dispose()
    if ($name -eq 'Status') { $script:snapshot = $null }
    if ($name -eq 'Diagnose' -and $code -in 0,2) {
        # Only diagnose.ps1 stdout belongs to the report. Neither stderr nor
        # the automatic status refresh is covered by its privacy check.
        $script:diagnosticReport = $job.Stdout.ToString()
    }
    try {
        if ($code -eq 0) {
            if ($name -eq 'Status') {
                $data = $job.Stdout.ToString() | ConvertFrom-Json
                foreach ($field in 'installed','service_running','steam_running') {
                    if ($data.$field -isnot [bool]) { throw "status.ps1: $field" }
                }
                $script:snapshot = $data
                if (-not $job.Refresh) {
                    Write-Log ($data | Select-Object version, service_running, task_owned, injection, steam_running, steam_location, debug_flag, cdp, cdp_port, media, media_port, mode | ConvertTo-Json)
                }
            }
            if (-not $job.Refresh) { $script:resultKey = 'Done' }
        } else {
            $script:resultKey = if ($name -eq 'Uninstall' -and $code -eq 2) { 'Movie' }
                elseif ($name -eq 'Diagnose' -and $code -eq 2) { 'Privacy' }
                else { 'Failed' }
            Write-Log "$($actions[$name].File) [$code] $($strings[$Lang][$resultKey])"
        }
    } catch {
        Write-Log $_.Exception.Message
        $script:resultKey = 'Failed'
    }
    $pending = $job.Pending
    $script:job = $null
    if ($pending) { Start-Action $pending }
    elseif ($name -ne 'Status') { Start-Action Status -Refresh }
    else { Update-Text }
}

# Poll async reads from the UI thread. A bounded batch keeps painting and
# language changes responsive without running PowerShell callbacks on pool threads.
function Read-Action {
    if (-not $job) { return }
    $batch = [Text.StringBuilder]::new()
    foreach ($stream in $job.Streams) {
        for ($i = 0; $i -lt 16 -and $stream.Task -and $stream.Task.IsCompleted; $i++) {
            try { $count = $stream.Task.GetAwaiter().GetResult() }
            catch { Write-Log $_.Exception.Message; $job.Incomplete = $true; $count = 0 }
            if (-not $count) { $stream.Task = $null; break }
            if (-not $stream.Error -and $job.Name -in 'Status','Diagnose' -and -not $job.Incomplete) {
                if ($job.Stdout.Length + $count -gt 1MB) { $job.Incomplete = $true }
                else { [void]$job.Stdout.Append($stream.Buffer, 0, $count) }
            }
            if ($stream.Error -or $job.Name -ne 'Status') { [void]$batch.Append($stream.Buffer, 0, $count) }
            $stream.Task = $stream.Reader.ReadAsync($stream.Buffer, 0, $stream.Buffer.Length)
        }
    }
    if ($batch.Length) { Write-Log ($batch.ToString()) -Raw }
    if (-not $job.Process.HasExited) {
        # Only the read-only probe can time out. Never interrupt a transaction.
        if ($job.Name -eq 'Status' -and $job.Clock.Elapsed.TotalSeconds -ge 30) {
            $job.Incomplete = $true
            try { $job.Process.Kill() } catch { if (-not $job.Process.HasExited) { Write-Log $_.Exception.Message } }
        }
        return
    }
    # A background helper may inherit a pipe handle. Drain queued lines but
    # don't wait for that helper to quit after the actual script has exited.
    # ExitTime can still be zero when HasExited first becomes true.
    if (-not $job.DrainClock) { $job.DrainClock = [Diagnostics.Stopwatch]::StartNew() }
    foreach ($stream in $job.Streams) {
        if ($stream.Task -and ($stream.Task.IsCompleted -or $job.DrainClock.Elapsed.TotalSeconds -lt 2)) { return }
    }
    foreach ($stream in $job.Streams) {
        # Only EOF clears Task. A timed-out stdout prefix is not a complete report.
        if ($stream.Task -and -not $stream.Error -and $job.Name -in 'Status','Diagnose') {
            $job.Incomplete = $true
        }
        $stream.Reader.Dispose()
    }
    Complete-Action
}

function Confirm-Action($name) {
    $t = $strings[$Lang]
    $message = if ($name -eq 'Install') { $t.Consent } else { $t.Remove }
    $answer = [MessageBox]::Show($form, $message, $t[$name], 'YesNo', 'Warning', 'Button2')
    if ($answer -eq 'Yes') { Start-Action $name }
}

function Initialize-Window {
    $form.AutoScaleMode = 'Dpi'
    $form.StartPosition = 'CenterScreen'
    $form.BackColor = $base
    $form.AutoScroll = $true
    $form.ShowIcon = $false
    $panel.BackColor = $base
    $form.Controls.Add($panel)
    $form.ClientSize = [Size]::new([int](872*$scale), [int](608*$scale))
    $bounds = [Screen]::PrimaryScreen.WorkingArea
    $form.Size = [Size]::new([Math]::Min($form.Width, $bounds.Width), [Math]::Min($form.Height, $bounds.Height))
    $form.MinimumSize = [Size]::new([Math]::Min($form.Width, [int](848*$scale)), [Math]::Min($form.Height, [int](530*$scale)))

    New-SetupControl Brand label 31 $base $ink $true
    $ui.Brand.Text = 'Continue?'
    New-SetupControl Title label 17 $base $muted
    foreach ($code in 'en','uk','ru') {
        New-SetupControl $code button 14 $card $ink $true
        $ui[$code].Text = $code.ToUpperInvariant()
        $ui[$code].Add_Click({ $script:Lang = $this.Name; Update-Text })
    }
    foreach ($key in 'Product','Helper','Steam','Port') {
        New-SetupControl $key badge 14 $card $muted
        New-SetupControl "Value$key" badge 16 $card $ink $true
    }
    $ui.Product.Text = 'Continue?'
    $ui.Steam.Text = 'Steam'
    New-SetupControl Rule label 14 $accent $accent
    New-SetupControl Safe label 15 $base $ink
    New-SetupControl Options label 15 $base $muted
    New-SetupControl Install button 16 $accent $base $true
    New-SetupControl Status button 15 $card $ink $true
    New-SetupControl Diagnose button 15 $card $ink $true
    New-SetupControl Uninstall button 15 $card $rose $true
    New-SetupControl Hint label 14 $base $ink
    New-SetupControl Log label 17 $base $ink $true
    New-SetupControl Indicator label 14 $base $accent
    New-SetupControl Guide button 14 $card $accent
    New-SetupControl Copy button 14 $card $accent
    New-SetupControl Output log 14 $console $ink

    $ui.Install.Add_Click({ Confirm-Action Install })
    $ui.Uninstall.Add_Click({ Confirm-Action Uninstall })
    $ui.Status.Add_Click({ Start-Action Status })
    # diagnose.ps1 prints its redacted report and never writes a report file.
    $ui.Diagnose.Add_Click({ Start-Action Diagnose })
    $ui.Guide.Add_Click({
        try {
            $target = Get-Guide
            if ($target -like 'https://*') { [void][Diagnostics.Process]::Start($target) }
            else {
                $info = [Diagnostics.ProcessStartInfo]::new((Join-Path $env:SystemRoot 'System32\notepad.exe'), ('"' + $target + '"'))
                $info.UseShellExecute = $false
                [void][Diagnostics.Process]::Start($info)
            }
        } catch { Write-Log $_.Exception.Message }
    })
    $ui.Copy.Add_Click({
        $text = if ($null -ne $diagnosticReport) { $diagnosticReport } else { $ui.Output.Text }
        if (-not $text) { return }
        try {
            [Clipboard]::SetText($text)
            $feedback.Stop()
            $feedback.Start()
            Update-Text
        } catch { Write-Log $_.Exception.Message }
    })
    $feedback.Interval = 1600
    $feedback.Add_Tick({ $feedback.Stop(); Update-Text })
    $timer.Interval = 60
    $timer.Add_Tick({ Read-Action })
    $form.Add_FormClosing({
        param($sender, $eventArgs)
        if ($job) {
            $eventArgs.Cancel = $true
            [void][MessageBox]::Show($form, $strings[$Lang].Wait, $form.Text, 'OK', 'Information')
        }
    })
    $form.Add_ClientSizeChanged({ if ($form.WindowState -ne 'Minimized') { Update-Layout } })
    Update-Layout
    Update-Text
}

function Test-Layout {
    $seen = @()
    foreach ($control in $panel.Controls) {
        if ($control.Width -le 0 -or $control.Height -le 0 -or -not $panel.ClientRectangle.Contains($control.Bounds)) {
            throw "Outside canvas: $($control.Name) $($control.Bounds)"
        }
        foreach ($other in $seen) {
            if ($control.Bounds.IntersectsWith($other.Bounds)) { throw "Overlap: $($control.Name), $($other.Name)" }
        }
        $seen += $control
        if ($control.Name -in 'Rule','Output') { continue }
        if (-not $control.Text) { throw "Missing text: $($control.Name)" }
        $needed = $control.GetPreferredSize([Size]::Empty)
        if ($needed.Width -gt $control.Width -or $needed.Height -gt $control.Height) {
            throw "$Lang / $scale / $($control.Name): $needed exceeds $($control.Size)"
        }
    }
}

function Test-Window {
    $initial = $Lang
    foreach ($code in 'en','uk','ru') {
        $script:Lang = $code
        foreach ($key in $strings.en.Keys) {
            if ([string]::IsNullOrWhiteSpace($strings[$code][$key])) { throw "Missing $code.$key" }
        }
        $script:snapshot = [pscustomobject]@{ installed=$true; version='0.3.0'; service_running=$true; steam_running=$true; cdp='steam' }
        $script:resultKey = 'Privacy'
        Update-Text
        Test-Layout
        $script:snapshot = [pscustomobject]@{ installed=$false; service_running=$false; steam_running=$false; cdp='other' }
        $script:resultKey = 'Movie'
        Update-Text
        $ui.Copy.Text = $strings[$code].Copied
        Test-Layout
        foreach ($hint in 'MovedSteam','MissingSteam') {
            $ui.Hint.Text = $strings[$code][$hint]
            Test-Layout
        }
        $script:snapshot.cdp = 'closed'
        $script:job = @{ Name = 'Status' }
        Update-Text
        Test-Layout
        $script:job = $null
        $script:snapshot = $null
        $script:resultKey = 'Failed'
        Update-Text
        Test-Layout
    }
    $script:Lang = $initial
}

function Get-Color($html) { [ColorTranslator]::FromHtml($html) }

try {
    try {
        Add-Type -Namespace ContinueSetup -Name Native -MemberDefinition @'
[System.Runtime.InteropServices.DllImport("user32.dll")]
public static extern bool SetProcessDPIAware();
'@
        [void][ContinueSetup.Native]::SetProcessDPIAware()
    } catch { } # The host may already have established DPI awareness.
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    [Application]::EnableVisualStyles()
    $base = Get-Color '#131e29'
    $card = Get-Color '#1c2a38'
    $ink = Get-Color '#e8edf3'
    $accent = Get-Color '#66c0f4'
    $muted = Get-Color '#b1c4d6'
    $console = Get-Color '#0d161f'
    $hover = Get-Color '#30475e'
    $lightBlue = Get-Color '#93d5fa'
    $green = Get-Color '#82d9b3'
    $amber = Get-Color '#ffcd89'
    $rose = Get-Color '#ffaca9'
    $job = $null
    $diagnosticReport = $null
    $snapshot = $null
    $resultKey = ''
    if ($SelfTest) { $scales = 1.0, 1.25, 1.5, 2.0 }
    else {
        if (-not [Environment]::UserInteractive) { throw 'An interactive Windows desktop is required.' }
        $graphics = [Graphics]::FromHwnd([IntPtr]::Zero)
        try { $scales = $graphics.DpiX / 96.0 } finally { $graphics.Dispose() }
    }
    foreach ($scale in $scales) {
        $form = [Form]::new()
        $panel = [Panel]::new()
        $timer = [Timer]::new()
        $feedback = [Timer]::new()
        $ui = @{}
        try {
            Initialize-Window
            if ($SelfTest) {
                Test-Window
                $form.MinimumSize = [Size]::Empty
                $form.ClientSize = [Size]::new([int](816*$scale), [int](466*$scale))
                Test-Window
            } else {
                $previous = [Console]::OutputEncoding
                try {
                    [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
                    $form.Add_Shown({ Start-Action Status -Refresh -Initial })
                    [Application]::Run($form)
                } finally { [Console]::OutputEncoding = $previous }
            }
        } finally {
            $timer.Dispose()
            $feedback.Dispose()
            foreach ($control in $ui.Values) { $control.Font.Dispose() }
            $form.Dispose()
        }
    }
    if ($SelfTest) { Write-Output "SelfTest OK: $Lang (100%, 125%, 150%, 200%)" }
} catch {
    [Console]::Error.WriteLine("Continue? Setup: $($_.Exception.Message) $($_.ScriptStackTrace)")
    exit 1
}
exit 0
