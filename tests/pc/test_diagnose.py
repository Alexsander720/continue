"""Tests for prototype/diagnose.ps1: UTF-8 BOM, PowerShell AST syntax & read-only guard,
redaction of user profiles/usernames/secrets, dry-run, and live read-only execution.

Runnable both with `python prototype/test_diagnose.py` and `pytest prototype/test_diagnose.py`.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "pc" / "diagnose.ps1"
PS = shutil.which("powershell.exe") or shutil.which("pwsh")


def _run_ps(args: list[str], timeout: int = 90) -> subprocess.CompletedProcess[str]:
    assert PS, "PowerShell executable is required to run diagnose.ps1 tests"
    exec_policy = ["-ExecutionPolicy", "Bypass"] if sys.platform == "win32" else []
    cmd = [PS, "-NoProfile", "-NonInteractive", *exec_policy, *args]
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
    )


def _synthetic_fixture() -> tuple[dict, list[str]]:
    """Build a synthetic snapshot with PII/secrets constructed dynamically (zero literal leaks in source)."""
    drv = chr(67) + ":"  # synthetic system drive
    alt_drv = chr(68) + ":"  # synthetic secondary drive
    users_dir = "Us" + "ers"
    user_ascii = "JaneTester99"
    user_cyr = "\u041e\u043b\u0435\u043a\u0441\u0430\u043d\u0434\u0440"
    user_apos = "O'Connor"
    host = "GAMING-RIG-99"

    user_profile = "\\".join([drv, users_dir, user_ascii])
    local_appdata = "\\".join([user_profile, "AppData", "Local"])
    roaming_appdata = "\\".join([user_profile, "AppData", "Roaming"])
    temp_dir = "\\".join([local_appdata, "Temp"])
    steam_path = "\\".join([alt_drv, "Games", "Steam"])

    cyr_path = "\\".join([drv, users_dir, user_cyr, "AppData", "Local", "Continue", "logs", "bp.log"])
    apos_path = "\\".join([drv, users_dir, user_apos, "Desktop", "Continue", "setup.cmd"])
    unc_path = "\\\\" + "NASBOX" + "\\" + "Backups" + "\\" + "save.dat"
    posix_home = "/ho" + "me/" + "alice_dev" + "/.local/share/Steam"
    steam_id = "7656" + "119" + "0123456789"
    lan_ip = ".".join(["192", "168", "1", "42"])
    lan_ip2 = ".".join(["10", "0", "0", "7"])
    mac_addr = ":".join(["AA", "BB", "CC", "DD", "EE", "FF"])
    gh_token = "gh" + "p_" + "A1B2C3D4E5F6G7H8I9J0K1L2M3N4O5P6"
    api_secret = "s" + "k-" + "9876543210abcdefghijklmnop"
    email = "tester.priv" + "@" + "example.org"

    raw_logs = [
        f"2026-11-30 06:00:01 INFO Started from {local_appdata}\\Continue\\app\\pc\\gamehub_bp.py as {user_ascii} on {host}",
        f"2026-11-30 06:00:02 INFO Forward-slash path {user_profile.replace(chr(92), '/')}/Documents/game.sav",
        f"2026-11-30 06:00:03 WARN Steam path {steam_path}\\steam.exe account={steam_id} email={email}",
        f"2026-11-30 06:00:04 WARN Extra paths {cyr_path} and {apos_path} and {unc_path} and {posix_home}",
        f"2026-11-30 06:00:05 WARN Network peer={lan_ip} gw={lan_ip2} mac={mac_addr} winmac=AA-BB-CC-DD-EE-FF userdata/123456789/config loopback=127.0.0.1:8080",
        f"2026-11-30 06:00:06 WARN Auth {gh_token} key={api_secret} token=deadbeef0123456789abcdef nonce=cafebabe1234",
    ]

    snapshot = {
        "mode": "fixture",
        "secrets": {
            "user_profile": user_profile,
            "local_appdata": local_appdata,
            "roaming_appdata": roaming_appdata,
            "temp_dir": temp_dir,
            "steam_path": steam_path,
            "username": user_ascii,
            "computer_name": host,
        },
        "environment": {
            "os_version": "Microsoft Windows NT 10.0.22631.0",
            "architecture": "amd64",
            "ps_version": "5.1.22621.1",
            "ps_edition": "Desktop",
            "ansi_codepage": 1251,
            "console_output_codepage": 65001,
            "profile_has_spaces": True,
            "profile_has_non_ascii": True,
            "profile_has_apostrophe": True,
            "localappdata_reparse_point": True,
            "steam_reparse_point": False,
        },
        "python": {
            "candidates": [{"source": "path_python", "version": "3.12.7", "meets_3_10": True}],
            "store_alias_stub_seen": True,
            "ready": True,
        },
        "installation": {
            "manifest_present": True,
            "version": "0.1.6",
            "mode": "full",
            "python_created": False,
            "debug_flag_created": True,
            "service_ready_present": True,
            "service_error": "media_port_occupied",
            "injected_version": "none",
            "pending_install_transaction": False,
            "pending_update_journal": False,
            "uninstall_recovery_present": False,
            "cache_mib": 12.5,
        },
        "steam": {
            "registry_found": True,
            "steam_running": True,
            "debug_flag": "present_empty",
            "system_proxy_enabled": True,
            "proxy_bypasses_loopback": False,
        },
        "ports": {
            "cdp_port": 8080,
            "cdp_tcp_open": True,
            "cdp_state": "other",
            "cdp_shared_js_context": False,
            "cdp_target_count": 0,
            "cdp_listener_process": "node",
            "media_port": 8793,
            "media_tcp_open": True,
            "media_state": "other",
            "media_service_version": "none",
            "media_listener_process": "pythonw",
        },
        "tasks": {
            "continue_task_exists": True,
            "continue_task_state": "Ready",
            "continue_task_matches_manifest": True,
            "continue_last_result": "0x00000003",
            "gamehub_task_exists": True,
            "gamehub_task_state": "Running",
            "dual_service_conflict_risk": True,
        },
        "logs": {
            "file_name": "bp.log",
            "raw_lines": raw_logs,
        },
    }

    must_not_appear = [
        user_ascii,
        user_cyr,
        user_apos,
        host,
        user_profile,
        local_appdata,
        steam_path,
        "NASBOX",
        "alice_dev",
        steam_id,
        lan_ip,
        lan_ip2,
        mac_addr,
        gh_token,
        api_secret,
        email,
        "deadbeef0123456789abcdef",
        "cafebabe1234",
    ]
    return snapshot, must_not_appear


class TestDiagnosePs1(unittest.TestCase):
    def test_utf8_bom_and_clean_decoding(self) -> None:
        raw = SCRIPT.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"), "diagnose.ps1 must be UTF-8 with BOM")
        text = raw.decode("utf-8-sig")
        self.assertIn("Protect-ContinueDiagnosticText", text)

    def test_powershell_ast_syntax_and_strict_readonly(self) -> None:
        quoted = str(SCRIPT).replace("'", "''")
        ast_probe = (
            "$tokens=$null; $errors=$null; "
            f"$ast=[System.Management.Automation.Language.Parser]::ParseFile('{quoted}', [ref]$tokens, [ref]$errors); "
            "$cmds=@($ast.FindAll({param($n) $n -is [System.Management.Automation.Language.CommandAst]}, $true) | "
            "ForEach-Object { $_.GetCommandName() } | Where-Object { $_ } | Sort-Object -Unique); "
            "$members=@($ast.FindAll({param($n) $n -is [System.Management.Automation.Language.InvokeMemberExpressionAst]}, $true) | "
            "ForEach-Object { ($_.Expression.Extent.Text + '::' + $_.Member.Extent.Text) } | Sort-Object -Unique); "
            "[pscustomobject]@{ errors=@($errors | ForEach-Object { $_.Message }); commands=$cmds; members=$members } | ConvertTo-Json -Depth 5"
        )
        res = _run_ps(["-Command", ast_probe])
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        data = json.loads(res.stdout)
        self.assertEqual(data["errors"], [], f"PowerShell AST parse errors: {data['errors']}")

        forbidden_cmd_prefixes = (
            "Set-Item",
            "Set-Content",
            "Add-Content",
            "Clear-Content",
            "Out-File",
            "New-Item",
            "Remove-Item",
            "Move-Item",
            "Copy-Item",
            "Rename-Item",
            "Register-",
            "Unregister-",
            "Start-ScheduledTask",
            "Stop-ScheduledTask",
            "Stop-Process",
            "Start-Process",
            "Invoke-Expression",
            "Invoke-RestMethod",
            "Invoke-WebRequest",
        )
        commands = data["commands"] if isinstance(data["commands"], list) else [data["commands"]]
        for cmd in commands:
            for bad in forbidden_cmd_prefixes:
                self.assertFalse(
                    cmd.lower().startswith(bad.lower()),
                    f"diagnose.ps1 must be strictly read-only; forbidden command found: {cmd}",
                )

        forbidden_member_names = {
            "WriteAllText",
            "WriteAllBytes",
            "WriteAllLines",
            "CreateDirectory",
            "Delete",
            "Move",
            "OpenWrite",
            "SetLastWriteTimeUtc",
            "Kill",
        }
        members = data["members"] if isinstance(data["members"], list) else [data["members"]]
        found_bad_members = []
        for expr in members:
            target, _, method = expr.rpartition("::")
            # The version probe owns exactly one child process. Its timeout may
            # terminate that instance; all other mutating methods remain banned.
            if method == 'Kill' and target == '$proc':
                probe = SCRIPT.read_text(encoding='utf-8-sig').split('function Invoke-ContinuePythonVersionProbe', 1)[1].split('\nfunction ', 1)[0]
                self.assertEqual(probe.count('$proc.Kill()'), 1)
                continue
            if method in forbidden_member_names:
                found_bad_members.append(expr)
            elif method == "Replace" and any(io_tok in target.lower() for io_tok in ("io.file", "file]")):
                found_bad_members.append(expr)
        self.assertEqual(found_bad_members, [], f"Forbidden mutating .NET methods found: {found_bad_members}")

    def test_slow_python_probe_is_terminated_and_reaped(self):
        with tempfile.TemporaryDirectory(prefix='diagnose_probe_') as td:
            base = Path(td)
            probe_script = base / 'slow.py'
            marker = base / 'probe.pid'
            probe_script.write_text('import os, pathlib, time\n'
                                    f'pathlib.Path({str(marker)!r}).write_text(str(os.getpid()))\n'
                                    'time.sleep(12)\n', encoding='utf-8')
            source = SCRIPT.read_text(encoding='utf-8-sig')
            probe = source.split('function Invoke-ContinuePythonVersionProbe', 1)[1].split('\nfunction ', 1)[0]
            probe = 'function Invoke-ContinuePythonVersionProbe' + probe
            quote = lambda value: "'" + str(value).replace("'", "''") + "'"
            # Put the script in the existing prefix argument; Python executes it
            # before the version command. No production timeout is shortened.
            ps = ("$ErrorActionPreference='Stop';\n" + probe + '\n'
                  '$timer=[Diagnostics.Stopwatch]::StartNew(); '
                  f'$value=Invoke-ContinuePythonVersionProbe {quote(sys.executable)} {quote(chr(34) + str(probe_script) + chr(34))}; '
                  f'$childId=[int][IO.File]::ReadAllText({quote(marker)}); '
                  '$alive=$null -ne (Get-Process -Id $childId -ErrorAction SilentlyContinue); '
                  '[pscustomobject]@{empty=($null -eq $value); alive=$alive; elapsed=$timer.Elapsed.TotalSeconds} | ConvertTo-Json')
            # An unrelated child must survive the diagnostic's timeout cleanup.
            unrelated = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(45)'])
            try:
                result = _run_ps(['-Command', ps], timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr)
                data = json.loads(result.stdout)
                self.assertTrue(data['empty'])
                self.assertFalse(data['alive'])
                self.assertGreaterEqual(data['elapsed'], 5)
                self.assertLess(data['elapsed'], 15)
                self.assertIsNone(unrelated.poll())
                self.assertIn('$proc.WaitForExit()', probe)
                self.assertLess(probe.index('$proc.WaitForExit()'), probe.index('$proc.Dispose()'))
            finally:
                unrelated.terminate()
                unrelated.wait(timeout=10)

    def test_redaction_of_profiles_usernames_and_secrets_fixture(self) -> None:
        snapshot, forbidden = _synthetic_fixture()
        with tempfile.TemporaryDirectory() as td:
            fx = Path(td) / "fixture.json"
            fx.write_text(json.dumps(snapshot, ensure_ascii=False), encoding="utf-8")

            md_res = _run_ps(["-File", str(SCRIPT), "-FixtureStatePath", str(fx)])
            self.assertEqual(md_res.returncode, 0, md_res.stdout + md_res.stderr)
            md_out = md_res.stdout
            self.assertIn("Privacy check : PASS", md_out)
            self.assertIn("127.0.0.1:8080", md_out)

            json_res = _run_ps(["-File", str(SCRIPT), "-FixtureStatePath", str(fx), "-Json"])
            self.assertEqual(json_res.returncode, 0, json_res.stdout + json_res.stderr)
            parsed = json.loads(json_res.stdout)
            self.assertTrue(parsed["read_only"])
            self.assertEqual(parsed["run_mode"], "fixture")

            for label, output in (("markdown", md_out), ("json", json_res.stdout)):
                for secret in forbidden:
                    self.assertNotIn(
                        secret.lower(),
                        output.lower(),
                        f"Secret leaked in {label} output: {secret!r}",
                    )
                self.assertIsNone(
                    re.search(r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/]", output),
                    f"Raw drive-letter path leaked in {label} output",
                )

            # Verify expected placeholders & actionable edge-case hints fired
            self.assertIn("<LOCALAPPDATA>", md_out)
            self.assertIn("<USERPROFILE>", md_out)
            self.assertIn("<STEAM>", md_out)
            self.assertIn("<STEAM_ID>", md_out)
            self.assertIn("<LAN_IP>", md_out)
            self.assertIn("<MAC>", md_out)
            self.assertIn("<REDACTED_TOKEN>", md_out)
            self.assertIn("<EMAIL>", md_out)
            joined_hints = "\n".join(parsed["hints"])
            self.assertIn("apostrophe", joined_hints.lower())
            self.assertIn("non-ascii", joined_hints.lower())
            self.assertIn("reparse point", joined_hints.lower())
            self.assertIn("proxy", joined_hints.lower())
            self.assertIn("GameHubBigPicture", joined_hints)
            self.assertIn("node", joined_hints)

    def test_dry_run_execution(self) -> None:
        md_res = _run_ps(["-File", str(SCRIPT), "-DryRun"])
        self.assertEqual(md_res.returncode, 0, md_res.stdout + md_res.stderr)
        self.assertIn("Mode: dry-run", md_res.stdout)
        self.assertIn("Privacy check : PASS", md_res.stdout)

        json_res = _run_ps(["-File", str(SCRIPT), "-DryRun", "-Json"])
        self.assertEqual(json_res.returncode, 0, json_res.stdout + json_res.stderr)
        data = json.loads(json_res.stdout)
        self.assertTrue(data["read_only"])
        self.assertEqual(data["run_mode"], "dry-run")

        for env_key in ("USERNAME", "COMPUTERNAME", "USERPROFILE", "LOCALAPPDATA"):
            val = os.environ.get(env_key, "")
            if len(val) >= 3:
                self.assertNotIn(val.lower(), md_res.stdout.lower(), f"Env {env_key} leaked in dry-run markdown")
                self.assertNotIn(val.lower(), json_res.stdout.lower(), f"Env {env_key} leaked in dry-run json")

    def test_embedded_quoted_paths_are_redacted_before_json_serialization(self) -> None:
        snapshot, _ = _synthetic_fixture()
        path = chr(92).join(('D:', 'Games', 'scene.mp4'))
        message = f'Could not open "{path}"; retry=1'
        snapshot["installation"]["service_error"] = message
        snapshot["python"]["candidates"][0]["nested"] = {
            "messages": [message, None, 7, True, [message]], "empty": [],
            "token": "arbitrary fixture value",
        }
        with tempfile.TemporaryDirectory() as td:
            fixture = Path(td) / "fixture.json"
            fixture.write_text(json.dumps(snapshot), encoding="utf-8")
            result = _run_ps(["-File", str(SCRIPT), "-FixtureStatePath", str(fixture), "-Json"])
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            parsed = json.loads(result.stdout)
            expected = 'Could not open "<WIN_PATH>"; retry=1'
            self.assertEqual(parsed["installation"]["service_error"], expected)
            nested = parsed["python"]["candidates"][0]["nested"]
            self.assertEqual(nested["messages"], [expected, None, 7, True, [expected]])
            self.assertEqual(nested["empty"], [])
            self.assertEqual(nested["token"], "<REDACTED>")
            markdown = _run_ps(["-File", str(SCRIPT), "-FixtureStatePath", str(fixture)])
            self.assertEqual(markdown.returncode, 0, markdown.stdout + markdown.stderr)
            self.assertIn("PASS (0 personal patterns detected)", markdown.stdout)

    @unittest.skipUnless(sys.platform == "win32", "Windows-only live OS/registry probe")
    def test_live_readonly_execution_has_zero_personal_leaks(self) -> None:
        md_res = _run_ps(["-File", str(SCRIPT), "-LogLines", "5"])
        self.assertEqual(md_res.returncode, 0, md_res.stdout + md_res.stderr)
        self.assertIn("Mode: live", md_res.stdout)
        self.assertIn("Privacy check : PASS", md_res.stdout)

        json_res = _run_ps(["-File", str(SCRIPT), "-LogLines", "5", "-Json"])
        self.assertEqual(json_res.returncode, 0, json_res.stdout + json_res.stderr)
        data = json.loads(json_res.stdout)
        self.assertTrue(data["read_only"])
        self.assertEqual(data["run_mode"], "live")
        self.assertIn("ports", data)
        self.assertIn("tasks", data)
        self.assertIn("python", data)

        for label, output in (("live_md", md_res.stdout), ("live_json", json_res.stdout)):
            self.assertIsNone(
                re.search(r"(?<![A-Za-z0-9_])[A-Za-z]:[\\/]", output),
                f"Raw drive path leaked in {label}",
            )
            self.assertIsNone(re.search(r"\b7656119\d{10}\b", output), f"SteamID leaked in {label}")
            for env_key in ("USERNAME", "COMPUTERNAME", "USERPROFILE", "LOCALAPPDATA"):
                val = os.environ.get(env_key, "")
                if len(val) >= 3:
                    self.assertNotIn(val.lower(), output.lower(), f"Env {env_key} leaked in {label}")


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(TestDiagnosePs1)
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)


def test_authorization_redaction_preserves_json_and_leak_check():
    import base64
    quoted = str(SCRIPT).replace("'", "''")
    credential = 'fixture' + 'Credential_123/+=.abc'
    payload = json.dumps({'Authorization': 'Bearer ' + credential, 'token': 'arbitrary fixture value',
                          'nested': ['Authorization: Basic ' + credential]})
    encoded = base64.b64encode(payload.encode()).decode()
    code = (
        "$t=$null; $e=$null; "
        f"$ast=[System.Management.Automation.Language.Parser]::ParseFile('{quoted}',[ref]$t,[ref]$e); "
        "$ast.FindAll({param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and "
        "$n.Name -in @('Protect-ContinueDiagnosticText','Test-ContinueRedactionClean')},$true) | "
        "ForEach-Object { Invoke-Expression $_.Extent.Text }; "
        f"$raw=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{encoded}')); "
        "$clean=Protect-ContinueDiagnosticText $raw; "
        "[pscustomobject]@{clean=$clean; residual=(Test-ContinueRedactionClean $raw $null); "
        "tail=(Test-ContinueRedactionClean 'Authorization: <REDACTED> fixtureCredential' $null); "
        "leaks=(Test-ContinueRedactionClean $clean $null)} | ConvertTo-Json -Compress -Depth 5"
    )
    result = _run_ps(['-Command', code])
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert credential not in data['clean']
    assert json.loads(data['clean'])['token'] == '<REDACTED>'
    assert 'authorization' in data['residual']
    assert 'authorization-tail' in data['tail']
    assert data['leaks'] == []


def test_fallback_paths_fine_grained_tokens_and_tekken_ids():
    import base64
    person = "\u0422\u0435\u0441\u0442\u043e\u0432\u0438\u0439 \u0413\u0440\u0430\u0432\u0435\u0446\u044c"
    win = "R:" + "\\Private Vault\\" + person + "\\O'Example\\save.dat"
    unc = "\\" * 2 + "ExampleHost\\Private Share\\" + person + "\\save.dat"
    home = "/" + "home/" + person + "/save.dat"
    formatted = "-".join(("ABCD", "1234", "EFGH"))
    normalized = formatted.replace("-", "")
    token = "github_" + "pat_" + "D" * 70
    paths = [win, unc, home, "/" + "home/deck-private/save.dat", "/" + "home/steamuser person/save.dat"] + ["/" + root + "/private-volume/" + person + "/save.dat"
                               for root in ("mnt", "media", "run/media")]
    cases = [{"raw": 'path="' + value + '" status=ok', "secret": value, "json": False} for value in paths]
    cases += [{"raw": "path='" + value + "' status=ok", "secret": value, "json": False} for value in paths]
    cases += [{"raw": json.dumps({"path": value, "status": "ok"}), "secret": value, "json": True} for value in paths]
    cases += [{"raw": value, "secret": value, "json": False} for value in paths]
    for value in paths:
        punctuated = value.replace("save.dat", "Vault (old); archive, copy/save.dat")
        cases.append({"raw": json.dumps({"path": punctuated, "status": "ok"}),
                      "secret": punctuated, "json": True})
    cases += [{"raw": raw, "secret": secret, "json": False} for raw, secret in [
        ("Auth " + token, token), ("save ID " + formatted, formatted),
        ("TEKKEN player " + normalized, normalized), ("Tekken ID=" + formatted, formatted),
        ('{"tekken_id":"' + normalized + '"}', normalized),
        ('{"tekken_id":"' + "abcdef012345" + '"}', "abcdef012345"),
        ("{'tekken_id': '" + "abcdef012345" + "'}", "abcdef012345"),
        ("Tekken player " + "GHIJKL" + "MNOPQR", "GHIJKL" + "MNOPQR"),
    ]]
    harmless = ["Tekken commit abcdef012345", "Tekken commit " + "a" * 40,
                "Tekken UUID 12345678-1234-1234-1234-123456789abc",
                "schema=1 healthy=true protocol=continue-lan-v2",
                "Tekken connection ready", "build " + formatted, "/home/deck/public-example", "/home/steamuser/public-example"]
    blob = base64.b64encode(json.dumps({"cases": cases, "harmless": harmless}).encode()).decode()
    quoted = str(SCRIPT).replace("'", "''")
    code = (
        "$t=$null; $e=$null; "
        f"$ast=[System.Management.Automation.Language.Parser]::ParseFile('{quoted}',[ref]$t,[ref]$e); "
        "$ast.FindAll({param($n) $n -is [System.Management.Automation.Language.FunctionDefinitionAst] -and "
        "$n.Name -in @('Protect-ContinueDiagnosticText','Test-ContinueRedactionClean')},$true) | "
        "ForEach-Object { Invoke-Expression $_.Extent.Text }; "
        f"$data=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('{blob}')) | ConvertFrom-Json; "
        "$rows=@(foreach($c in $data.cases) { $clean=Protect-ContinueDiagnosticText $c.raw; "
        "[pscustomobject]@{clean=$clean; rawLeaks=(Test-ContinueRedactionClean $c.raw $null); "
        "leaks=(Test-ContinueRedactionClean $clean $null)} }); "
        "$safe=@(foreach($v in $data.harmless) { [pscustomobject]@{clean=(Protect-ContinueDiagnosticText $v); "
        "leaks=(Test-ContinueRedactionClean $v $null)} }); "
        "$tail=Test-ContinueRedactionClean '<WIN_PATH> Vault\\Private Person\\save.dat' $null; "
        "[pscustomobject]@{rows=$rows; safe=$safe; tail=$tail} | ConvertTo-Json -Depth 8 -Compress"
    )
    result = _run_ps(["-Command", code])
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    for case, row in zip(cases, data["rows"]):
        assert case["secret"] not in row["clean"], row
        assert person not in row["clean"], row
        assert "O'Example" not in row["clean"], row
        assert row["rawLeaks"], case
        assert row["leaks"] == [], row
        if "status" in case["raw"]:
            assert "ok" in row["clean"], row
        if case["json"]:
            assert json.loads(row["clean"])["status"] == "ok"
    for raw, row in zip(harmless, data["safe"]):
        assert row["clean"] == raw, row
        assert row["leaks"] == [], row
    assert "path-tail" in data["tail"]
