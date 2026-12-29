"""Safe GUI and launcher tests. No lifecycle script from the checkout is executed."""
import ast
import codecs
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[1]
GUI = ROOT / "pc" / "Continue-Setup.ps1"
CMD = ROOT / "pc" / "setup.cmd"
PS = shutil.which("powershell.exe")
windows = pytest.mark.skipif(os.name != "nt" or not PS, reason="Windows PowerShell 5.1 required")


def run_ps(*args):
    result = subprocess.run(
        [PS, "-NoProfile", "-ExecutionPolicy", "Bypass", "-STA", *args],
        cwd=ROOT, stdin=subprocess.DEVNULL, capture_output=True, timeout=60,
    )
    assert result.returncode == 0, (result.stdout + result.stderr).decode("utf-8", "replace")
    return result.stdout.decode("utf-8-sig").strip()


def test_pc_zip_includes_both_entry_points():
    tree = ast.parse((ROOT / "tools/build_pc_zip.py").read_text(encoding="utf-8"))
    allow = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign)
                 and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "PC_ALLOWLIST")
    for name in (GUI.name, CMD.name):
        assert allow.count(name) == 1


def test_gui_utf8_bom_and_launcher_contract():
    assert GUI.read_bytes().startswith(codecs.BOM_UTF8)
    text = GUI.read_text(encoding="utf-8-sig")
    assert "[System.Globalization.CultureInfo]::CurrentUICulture.TwoLetterISOLanguageName" in text
    assert "127.0.0.1:8080" in text
    batch = CMD.read_text(encoding="ascii")
    assert '-STA -File "%~dp0Continue-Setup.ps1"' in batch
    assert '-File "%~dp0install.ps1" %forward%' in batch
    assert "--cli" in batch
    assert "runas" not in batch.lower()


@windows
def test_ps51_ast_and_every_child_parameter():
    # SafeGetValue only evaluates literals. Parse the scripts without importing them.
    result = run_ps("-Command", r"""
        $ErrorActionPreference = 'Stop'
        if ($PSVersionTable.PSVersion.ToString(2) -ne '5.1') { throw 'Expected Windows PowerShell 5.1' }
        function Read-Ast($file) {
            $errors = $null
            $tree = [System.Management.Automation.Language.Parser]::ParseFile(
                (Resolve-Path -LiteralPath "pc\$file"), [ref]$null, [ref]$errors)
            if ($errors.Count) { throw ($errors -join "\n") }
            return $tree
        }
        $setup = Read-Ast 'Continue-Setup.ps1'
        $assignment = $setup.Find({param($node)
            $node -is [System.Management.Automation.Language.AssignmentStatementAst] -and
                $node.Left.Extent.Text -eq '$actions'
        }, $true)
        $actions = $assignment.Right.Expression.SafeGetValue()
        foreach ($entry in $actions.Values) {
            $parameters = (Read-Ast $entry.File).ParamBlock.Parameters.Name.VariablePath.UserPath
            foreach ($flag in $entry.Flags) {
                if ($flag.TrimStart('-') -notin $parameters) { throw "$($entry.File) has no $flag" }
            }
        }
        $actions | ConvertTo-Json -Depth 5
    """)
    actions = json.loads(result)
    assert {k: (v["File"], set(v["Flags"])) for k, v in actions.items()} == {
        "Install": ("install.ps1", {"-AcceptDebugPort", "-NonInteractive"}),
        "Uninstall": ("uninstall.ps1", {"-KeepData", "-NonInteractive"}),
        "Status": ("status.ps1", {"-Json", "-NonInteractive"}),
        "Diagnose": ("diagnose.ps1", set()),
    }


@windows
@pytest.mark.parametrize("lang, expected", [
    ("en", "en"), ("ru", "ru"), ("uk", "uk"), ("de", "en"), ("invalid", "en"), ("", "en"),
])
def test_selftest(lang, expected):
    out = run_ps("-File", str(GUI), "-SelfTest", "-Lang", lang)
    assert f"SelfTest OK: {expected} (100%, 125%, 150%, 200%)" in out


@windows
@pytest.mark.parametrize("culture", ["de-DE", "fr-FR"])
def test_selftest_unsupported_ui_culture(culture):
    out = run_ps("-Command", rf"""
        [Threading.Thread]::CurrentThread.CurrentUICulture = [cultureinfo]::GetCultureInfo('{culture}')
        & .\pc\Continue-Setup.ps1 -SelfTest
        exit $LASTEXITCODE
    """)
    assert "SelfTest OK: en " in out


@windows
@pytest.mark.parametrize("args", [
    [], ["--cli"], ["/h"], ["-NoRestart", "-Silent"],
    ["--cli", "-SourceRoot", "a & b! (2)", "-NonInteractive"],
    ["--cli", "-SourceRoot", "a & b! (2)\\", "-NonInteractive"],
    ["-SourceRoot", "a --cli folder", "--cli", "-AcceptDebugPort"],
    ["-a", "-b", "-c", "-d", "--cli", "-e", "-f", "-g", "-h", "-i", "-j"],
])
def test_cmd_routes_arguments_to_recorders(tmp_path, args):
    check_launcher(tmp_path, args)


@windows
def test_cmd_literal_package_name_and_percent_argument(tmp_path):
    # Launch by relative name as in a double click. An outer CALL would parse
    # percent variables itself before the launcher gets control.
    package = tmp_path / "Пакет's & (100%) %TEMP%!"
    package.mkdir()
    batch = CMD.read_text(encoding="ascii").replace("install.ps1", "record.ps1")
    (package / CMD.name).write_text(batch, encoding="ascii")
    (package / "record.ps1").write_text("""
        [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
        @{path=$PSScriptRoot; args=@($args)} | ConvertTo-Json -Compress
    """, encoding="ascii")
    folder = "Київ's & (50%)!"
    proc = subprocess.run(["cmd.exe", "/d", "/v:off", "/c", CMD.name, "--cli", "-SourceRoot", folder],
                          cwd=package, stdin=subprocess.DEVNULL, capture_output=True, timeout=30, check=True)
    assert json.loads(proc.stdout) == {"path": str(package), "args": ["-SourceRoot", folder]}


@windows
@pytest.mark.parametrize("prefix", [[], ["--cli"]])
def test_cmd_literal_trailing_backslash(tmp_path, prefix):
    # An interactive cmd user types one final backslash. Passing an argv list
    # to subprocess would double it before setup.cmd ever sees the argument.
    directory = str(tmp_path / "My Dir & files! (2)") + "\\"
    args = [*prefix, "-InstallDir", directory, "-NoRestart"]
    check_launcher(tmp_path, args, raw=True)


def check_launcher(tmp_path, args, raw=False):
    # Never put a real install.ps1 or GUI alongside the copied launcher.
    package = tmp_path / "test & package!"
    package.mkdir()
    batch = CMD.read_text(encoding="ascii").replace("install.ps1", "record.ps1")
    (package / CMD.name).write_text(batch, encoding="ascii", newline="\n")
    for script in ("record.ps1", GUI.name):
        (package / script).write_text("""
            [Console]::WriteLine((@{file=$MyInvocation.MyCommand.Name; args=@($args);
                sta=[Threading.Thread]::CurrentThread.ApartmentState.ToString()} | ConvertTo-Json -Compress))
            if ($MyInvocation.MyCommand.Name -eq 'record.ps1') { exit 17 }
        """, encoding="ascii")
    command = ["cmd.exe", "/d", "/v:off", "/c", "call", str(package / CMD.name)]
    if raw:
        command = subprocess.list2cmdline(command) + " " + " ".join(
            f'"{arg}"' if " " in arg else arg for arg in args
        )
    else:
        command.extend(args)
    result = subprocess.run(
        command,
        stdin=subprocess.DEVNULL, capture_output=True, timeout=30, cwd=tmp_path,
    )
    assert result.returncode == (17 if args else 0), (result.stdout, result.stderr)
    recorded = json.loads(result.stdout)
    assert recorded["file"] == ("record.ps1" if args else GUI.name)
    assert recorded["args"] == [a for a in args if a != "--cli"]
    if not args:
        assert recorded["sta"] == "STA"


def run_window_probe(tmp_path, harness, lang="uk"):
    # Replace the message loop and clipboard sink only in this isolated copy.
    source = GUI.read_text(encoding="utf-8-sig")
    assert source.count("[Application]::Run($form)") == 1
    assert source.count("[Clipboard]::SetText(") == 1
    source = source.replace("[Clipboard]::SetText(", "$script:copied = (")
    source = source.replace("[void][Diagnostics.Process]::Start($info)", "$script:guideStart = $info")
    source = source.replace("'install.ps1'", "'add-recorder.ps1'").replace("'uninstall.ps1'", "'remove-recorder.ps1'")
    probe = tmp_path / GUI.name
    probe.write_text(source.replace("[Application]::Run($form)", harness), encoding="utf-8-sig")
    return run_ps("-File", str(probe), "-Lang", lang)


@windows
def test_startup_click_queues_once_and_paths_are_literal(tmp_path):
    package = tmp_path / "Їжак's & (100%) %TEMP%!"
    folder = package / "pc"
    folder.mkdir(parents=True)
    (package / "docs").mkdir()
    (package / "docs/install-pc.uk.md").write_text("fixture")
    (folder / "status.ps1").write_text("""
        Start-Sleep -Milliseconds 150
        @{installed=$false; service_running=$false; steam_running=$false} | ConvertTo-Json
    """)
    for action in ("add", "remove"):
        (folder / f"{action}-recorder.ps1").write_text("""
            [IO.File]::AppendAllText((Join-Path $PSScriptRoot 'calls'), ($args -join ' ') + '|')
        """)
    harness = r"""
        $click = [Button].GetMethod('OnClick', [Reflection.BindingFlags]'Instance,NonPublic')
        $click.Invoke($ui.Guide, @([EventArgs]::Empty))
        $doc = Join-Path ([IO.Path]::GetDirectoryName($PSScriptRoot)) 'docs\install-pc.uk.md'
        if ($guideStart.UseShellExecute -or $guideStart.Arguments -ne ('"' + $doc + '"')) { throw 'guide path' }
        Start-Action Status -Refresh -Initial
        $first = $job.Process
        if (-not $ui.Install.Enabled) { throw 'first click disabled' }
        Start-Action Install
        Start-Action Uninstall
        if ($job.Process -ne $first -or $job.Pending -ne 'Install' -or $ui.Install.Enabled) { throw 'startup race' }
        while ($job) { Read-Action; Start-Sleep -Milliseconds 10 }
        if ($resultKey -ne 'Done' -or -not $snapshot) { throw $ui.Output.Text }
        Start-Action Uninstall
        while ($job) { Read-Action; Start-Sleep -Milliseconds 10 }
        if ($resultKey -ne 'Done') { throw $ui.Output.Text }
        Write-Output 'queued'
    """
    assert run_window_probe(folder, harness) == "queued"
    assert (folder / "calls").read_text() == "-AcceptDebugPort -NonInteractive|-KeepData -NonInteractive|"


@windows
def test_log_bounded_for_long_line_and_burst_and_failed_diagnostic_is_not_copied(tmp_path):
    (tmp_path / "diagnose.ps1").write_text("""
        [Console]::Write('x' * 1100000)
        [Console]::Write(("row" + [Environment]::NewLine) * 24000)
        [Console]::WriteLine('last line')
        [Console]::Error.WriteLine('private stderr')
    """)
    (tmp_path / "status.ps1").write_text("""
        @{installed=$false; service_running=$false; steam_running=$false} | ConvertTo-Json
    """)
    harness = r"""
        Start-Action Diagnose
        while ($job) {
            Read-Action
            if ($ui.Output.TextLength -gt 32768 -or $job.Stdout.Length -gt 1MB) { throw 'unbounded' }
            Start-Sleep -Milliseconds 1
        }
        if ($ui.Copy.Enabled -or $diagnosticReport -ne '' -or $resultKey -ne 'Failed' -or
            -not $ui.Output.Text.Contains('last line')) { throw 'partial report' }
        Write-Output 'bounded'
    """
    assert run_window_probe(tmp_path, harness) == "bounded"


@windows
def test_diagnostic_drain_timeout_disables_copy(tmp_path):
    (tmp_path / "status.ps1").write_text("""
        @{installed=$true; service_running=$true; steam_running=$false} | ConvertTo-Json
    """)
    harness = r"""
        foreach ($code in 0,2) {
            $exited = [pscustomobject]@{HasExited=$true; ExitCode=$code; ExitTime=[DateTime]::FromFileTime(0)}
            $exited | Add-Member ScriptMethod Dispose {}
            $pending = [Threading.Tasks.TaskCompletionSource[int]]::new()
            $stdout = @{Task=$pending.Task; Error=$false; Reader=[IO.StringReader]::new('')}
            $script:diagnosticReport = ''
            $script:job = @{Name='Diagnose'; Process=$exited; Streams=@($stdout)
                            Stdout=[Text.StringBuilder]::new('partial report')}
            Read-Action
            if ($job.Name -ne 'Diagnose') { throw 'invalid exit timestamp cut short the drain' }
            $job.DrainClock = @{Elapsed=[TimeSpan]::FromSeconds(3)}
            Read-Action
            if ($job.Name -ne 'Status') { throw 'did not release the diagnostic job' }
            while ($job) { Read-Action; Start-Sleep -Milliseconds 10 }
            if ($resultKey -ne 'Failed' -or $diagnosticReport -ne '' -or $ui.Copy.Enabled) {
                throw "partial stdout available for exit code $code"
            }
        }
        Write-Output 'discarded'
    """
    assert run_window_probe(tmp_path, harness) == "discarded"


@windows
def test_initial_probe_timeout_releases_ui(tmp_path):
    (tmp_path / "status.ps1").write_text("Start-Sleep -Seconds 45", encoding="ascii")
    harness = r"""
        Start-Action Status -Initial -Refresh
        $job.Clock = @{Elapsed=[TimeSpan]::FromSeconds(31)}
        while ($job) { Read-Action; Start-Sleep -Milliseconds 20 }
        if ($resultKey -ne 'Failed' -or -not $ui.Install.Enabled) { throw 'probe still busy' }
        foreach ($location in 'moved','missing') {
            $script:snapshot = @{steam_location=$location}
            if ((Get-StatusHintKey) -ne ($location + 'Steam')) { throw 'stale status' }
        }
        Write-Output 'released'
    """
    assert run_window_probe(tmp_path, harness) == "released"


@windows
def test_async_utf8_two_pipes_and_followup_status(tmp_path):
    # Exercise the real process pump against controlled output in an isolated
    # directory. No form is shown and there are no installation scripts here.
    (tmp_path / "diagnose.ps1").write_text("""
        if ($env:PYTHONIOENCODING -ne 'utf-8') { exit 1 }
        Write-Host 'Їжак'
        [Console]::Error.WriteLine('Ошибка')
        Start-Sleep -Milliseconds 600
        exit 2
    """, encoding="utf-8-sig")
    (tmp_path / "status.ps1").write_text("""
        param([switch]$Json, [switch]$NonInteractive)
        if (-not ($Json -and $NonInteractive)) { exit 1 }
        @{installed=$true; version='0.3.0'; service_running=$true; steam_running=$false;
            cdp='closed'; hint='English CLI hint'} | ConvertTo-Json
    """, encoding="utf-8-sig")
    harness = r"""
        Start-Action Diagnose
        if ($ui.Install.Enabled -or $ui.Status.Enabled) { throw 'actions still enabled' }
        $live = $false
        while ($job) {
            [Application]::DoEvents()
        if ($job.Name -eq 'Diagnose' -and -not $job.Process.HasExited -and
                $ui.Output.Text.Contains('Їжак') -and $ui.Output.Text.Contains('Ошибка')) { $live = $true }
            Start-Sleep -Milliseconds 20
        }
        if (-not $live -or $resultKey -ne 'Privacy') { throw "stream failure $($ui.Output.Text)" }
        if (-not $ui.Install.Enabled -or $ui.ValueProduct.Text -notmatch 'v0\.3\.0' -or
            $ui.ValueSteam.Text -ne $strings.uk.Stopped -or $ui.ValuePort.Text -ne $strings.uk.Closed) {
            throw 'status refresh failed'
        }
        Start-Action Status
        while ($job) { [Application]::DoEvents(); Start-Sleep -Milliseconds 20 }
        if (-not $ui.Output.Text.Contains('service_running') -or $ui.Output.Text.Contains('English CLI hint') -or
            $ui.Hint.Text -ne 'Запусти Steam і відкрий сторінку гри.') { throw 'wrong status details' }
        $click = [Button].GetMethod('OnClick', [Reflection.BindingFlags]'Instance,NonPublic')
        $click.Invoke($ui.ru, @([EventArgs]::Empty))
        if ($ui.Install.Text -ne $strings.ru.Install -or $ui.ValuePort.Text -ne $strings.ru.Closed -or
            $ui.Hint.Text -ne 'Запусти Steam и открой страницу игры.') {
            throw 'live language switch failed'
        }
        Write-Output 'pump OK'
    """
    assert run_window_probe(tmp_path, harness) == "pump OK"


@windows
def test_timer_start_failure_releases_child_and_form(tmp_path):
    (tmp_path / "status.ps1").write_text("Start-Sleep -Seconds 15", encoding="ascii")
    harness = r"""
        $timer | Add-Member -Force -MemberType ScriptMethod -Name Start -Value {
            $script:original = $job.Process
            $script:child = [Diagnostics.Process]::GetProcessById($original.Id)
            [void]$child.Handle
            throw 'poll startup failure'
        }
        try {
            Start-Action Status
            if (-not $child -or -not $child.WaitForExit(3000)) { throw 'child still running' }
            if ($null -ne $original.Id) { throw 'process handle not disposed' }
            if ($job -or $timer.Enabled -or $resultKey -ne 'Failed' -or
                -not $ui.Output.Text.Contains('poll startup failure')) { throw 'failed startup state' }
            foreach ($key in $actions.Keys) {
                if (-not $ui[$key].Enabled) { throw "$key still disabled" }
            }
            $closing = [FormClosingEventArgs]::new([CloseReason]::UserClosing, $false)
            $close = [Form].GetMethod('OnFormClosing', [Reflection.BindingFlags]'Instance,NonPublic')
            $close.Invoke($form, @($closing))
            if ($closing.Cancel) { throw 'close blocked' }
            Write-Output 'cleanup OK'
        } finally {
            if ($child) {
                if (-not $child.HasExited) { $child.Kill() }
                $child.Dispose()
            }
        }
    """
    assert run_window_probe(tmp_path, harness) == "cleanup OK"


@windows
def test_copy_after_diagnostics_excludes_previous_and_followup_output(tmp_path):
    (tmp_path / "diagnose.ps1").write_text("""
        [Console]::Error.WriteLine('private stderr path')
        Write-Output 'Privacy check : PASS'
    """, encoding="ascii")
    (tmp_path / "status.ps1").write_text("""
        [Console]::Error.WriteLine('private refresh path')
        exit 1
    """, encoding="ascii")
    harness = r"""
        Write-Log 'private install path'
        Start-Action Diagnose
        if ($ui.Output.TextLength -or $ui.Copy.Enabled) { throw 'old or incomplete report available' }
        while ($job) { [Application]::DoEvents(); Start-Sleep -Milliseconds 20 }
        if (-not $ui.Copy.Enabled -or -not $ui.Output.Text.Contains('private stderr path') -or
            -not $ui.Output.Text.Contains('private refresh path')) { throw 'missing fixture output' }
        $click = [Button].GetMethod('OnClick', [Reflection.BindingFlags]'Instance,NonPublic')
        $click.Invoke($ui.Copy, @([EventArgs]::Empty))
        if ($copied.Trim() -ne 'Privacy check : PASS') { throw "unsafe copy: $copied" }
        Start-Action Status
        while ($job) { [Application]::DoEvents(); Start-Sleep -Milliseconds 20 }
        $click.Invoke($ui.Copy, @([EventArgs]::Empty))
        if (-not $copied.Contains('private refresh path') -or $copied.Contains('PASS')) {
            throw 'stale diagnostics after another action'
        }
        Write-Output 'copy OK'
    """
    assert run_window_probe(tmp_path, harness) == "copy OK"


@windows
@pytest.mark.parametrize("lang", ["en", "uk", "ru"])
def test_initial_hint_and_install_guidance(tmp_path, lang):
    (tmp_path / "status.ps1").write_text("""
        @{installed=$false; service_running=$false; steam_running=$false;
            hint='English CLI hint'} | ConvertTo-Json
    """, encoding="ascii")
    harness = r"""
        $t = $strings[$Lang]
        if ($ui.Hint.Text -ne $t.Checking -or $ui.ValueProduct.Text -ne $t.Unknown -or
            $ui.Helper.Text -ne $t.Helper) { throw 'wrong initial language' }
        Start-Action Status -Refresh
        while ($job) { [Application]::DoEvents(); Start-Sleep -Milliseconds 20 }
        if ($ui.Output.Text.Contains('English CLI hint') -or $ui.ValueProduct.Text -ne $t.Missing -or
            $ui.Hint.Text -ne $t.NeedInstall -or -not $ui.Hint.Text.Contains($t.Install)) {
            throw 'wrong startup hint'
        }
        $restart = @{
            en = 'After installation finishes, close your games and restart Steam yourself.'
            uk = 'Після завершення встановлення закрий ігри й перезапусти Steam самостійно.'
            ru = 'После завершения установки закрой игры и перезапусти Steam самостоятельно.'
        }
        if (-not $t.Consent.Contains($restart[$Lang])) { throw 'missing manual restart guidance' }
        Write-Output 'language OK'
    """
    assert run_window_probe(tmp_path, harness, lang) == "language OK"
