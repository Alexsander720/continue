"""Public examples have exact exceptions; unrelated leaks never inherit them."""
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("privacy_scanner", ROOT / "tools/scan_private.py")
scanner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scanner)


def leak_cases():
    person = "\u041f\u0440\u0438\u0432\u0430\u0442\u043d\u0430 \u041e\u0441\u043e\u0431\u0430"
    formatted = "-".join(("ABCD", "1234", "EFGH"))
    return [
        ("token", "github_" + "pat_" + "X" * 70),
        ("local-path", "R:" + "\\Private Vault\\" + person + "\\O'Example\\save.dat"),
        ("unc-path", "\\" * 2 + "ExampleHost\\Private Share\\" + person + "\\save.dat"),
        ("personal-home", "/" + "home/" + person + "/save.dat"),
        ("personal-home", "/" + "home/Private Person/save.dat"),
        ("personal-home", "/" + "home/deck-private/save.dat"),
        ("personal-home", "/" + "home/steamuser person/save.dat"),
        *[("mount-path", "/" + root + "/private-volume/" + person + "/save.dat")
          for root in ("mnt", "media", "run/media")],
        ("tekken-id", "Tekken save " + formatted),
        ("tekken-id", "Tekken player " + formatted.replace("-", "")),
        ("tekken-id", "Tekken player " + "GHIJKL" + "MNOPQR"),
        ("tekken-id", json.dumps({"tekken_id": "abcdef" + "012345"})),
    ]


@pytest.mark.parametrize("rule,secret", leak_cases())
@pytest.mark.parametrize("relative", ["leak.txt", "docs/tekken-wavu.md", "tests/pc/test_public_drives.py",
                                      "site/leak.js", "games/demo/reader.py"])
def test_synthetic_leaks_detected_even_at_example_paths(tmp_path, rule, secret, relative):
    path = tmp_path / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(secret + "\n", encoding="utf-8")
    findings = scanner.scan_tree(tmp_path)
    assert any(item["rule"] == rule for item in findings)
    assert secret not in json.dumps(findings)


def test_intentional_examples_have_no_blanket_path_or_rule_exemptions(tmp_path):
    relative = "tests/pc/test_public_drives.py"
    example = next(line for line in (ROOT / relative).read_text(encoding="utf-8").splitlines()
                   if scanner.RULES["local-path"].search(line))
    path = tmp_path / relative
    path.parent.mkdir(parents=True)
    path.write_text(example + "\n", encoding="utf-8")
    assert scanner.scan_tree(tmp_path) == []
    for rule, secret in leak_cases():
        path.write_text(example + " # " + secret + "\n", encoding="utf-8")
        assert any(item["rule"] == rule for item in scanner.scan_tree(tmp_path))


def test_hashes_uuid_and_messages_are_not_identifiers(tmp_path):
    text = "\n".join(["Tekken commit abcdef012345", "Tekken hash " + "a" * 40,
                      "Tekken UUID 12345678-1234-1234-1234-123456789abc",
                      "Tekken connection ready", "schema=1 healthy=true"])
    (tmp_path / "safe.txt").write_text(text, encoding="utf-8")
    assert scanner.scan_tree(tmp_path) == []


def test_real_public_tree_has_zero_findings():
    result = subprocess.run([sys.executable, "-B", str(ROOT / "tools/scan_private.py")],
                            cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert result.returncode == 0, result.stdout + result.stderr
    assert result.stdout.strip() == "Private scan: 0 findings"
