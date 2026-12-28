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
    assert '-File "%~dp0install.ps1" %*' in batch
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
@pytest.mark.parametrize("lang", ["en", "ru", "uk"])
def test_selftest(lang):
    out = run_ps("-File", str(GUI), "-SelfTest", "-Lang", lang)
    assert f"SelfTest OK: {lang} (100%, 125%, 150%, 200%)" in out


@windows
@pytest.mark.parametrize("args", [
    [], ["--cli"], ["/h"], ["-NoRestart", "-Silent"],
    ["--cli", "-SourceRoot", "a & b! (2)", "-NonInteractive"],
    ["-SourceRoot", "a --cli folder", "--cli", "-AcceptDebugPort"],
    ["-a", "-b", "-c", "-d", "--cli", "-e", "-f", "-g", "-h", "-i", "-j"],
])
def test_cmd_routes_arguments_to_recorders(tmp_path, args):
    # Never put a real install.ps1 or GUI alongside the copied launcher.
    package = tmp_path / "test package"
    package.mkdir()
    batch = CMD.read_text(encoding="ascii").replace("install.ps1", "record.ps1")
    (package / CMD.name).write_text(batch, encoding="ascii", newline="\n")
    for script in ("record.ps1", GUI.name):
        (package / script).write_text("""
            [Console]::WriteLine((@{file=$MyInvocation.MyCommand.Name; args=@($args);
                sta=[Threading.Thread]::CurrentThread.ApartmentState.ToString()} | ConvertTo-Json -Compress))
            if ($MyInvocation.MyCommand.Name -eq 'record.ps1') { exit 17 }
        """, encoding="ascii")
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", "call", str(package / CMD.name), *args],
        stdin=subprocess.DEVNULL, capture_output=True, timeout=30, cwd=tmp_path,
    )
    assert result.returncode == (17 if args else 0), (result.stdout, result.stderr)
    recorded = json.loads(result.stdout)
    assert recorded["file"] == ("record.ps1" if args else GUI.name)
    assert recorded["args"] == [a for a in args if a != "--cli"]
    if not args:
        assert recorded["sta"] == "STA"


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
            cdp='closed'; hint='Перевірка'} | ConvertTo-Json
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
        if (-not $ui.Output.Text.Contains('Перевірка')) { throw 'missing details' }
        $click = [Button].GetMethod('OnClick', [Reflection.BindingFlags]'Instance,NonPublic')
        $click.Invoke($ui.ru, @([EventArgs]::Empty))
        if ($ui.Install.Text -ne $strings.ru.Install -or $ui.ValuePort.Text -ne $strings.ru.Closed) {
            throw 'live language switch failed'
        }
        Write-Output 'pump OK'
    """
    source = GUI.read_text(encoding="utf-8-sig")
    assert source.count("[Application]::Run($form)") == 1
    probe = tmp_path / GUI.name
    probe.write_text(source.replace("[Application]::Run($form)", harness), encoding="utf-8-sig")
    assert run_ps("-File", str(probe), "-Lang", "uk") == "pump OK"
