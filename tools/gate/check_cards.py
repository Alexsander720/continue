"""Stdlib proof gate for games/<slug>/reader.py, adapted from the research gate.

Input stages are paths relative to games/<slug>; the name tables are data/<slug>.<lang>.json or
games/<slug>/data/*.json made locally, or the one shipped with the plugin. It never uses owner directories.
Reader execution occurs in an isolated subprocess with an offline audit guard,
copied stage files, bounded parsing time and (where available) memory limits.
"""
from __future__ import annotations
import argparse
import ast
import contextlib
import importlib.util
import inspect
import io
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.parse

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
CONTRACT = {"place", "chapter", "objective", "progress", "facts", "proven", "unproven", "fact_sources"}
WORDS = re.compile(r"[^\W\d_]{3,}", re.UNICODE)
SLUG = re.compile(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*")


def static_errors(path: Path) -> list[str]:
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, OSError) as error:
        return [f"cannot inspect reader: {type(error).__name__}"]
    errors = []
    display_fields = {"place", "chapter", "objective", "value"}
    # Resolve each use when it is visited, rather than using the last assignment
    # to a spelling anywhere in the file. Metadata exemptions follow dictionary
    # identities, so aliases survive reassignment without crossing local scopes.
    resolved = {}
    source_maps = set()

    def resolve_alias(expression):
        return resolved.get(id(expression), expression)

    class LocalNames(ast.NodeVisitor):
        def __init__(self):
            self.names = set()

        def visit_Name(self, node):
            if isinstance(node.ctx, (ast.Store, ast.Del)):
                self.names.add(node.id)

        def visit_FunctionDef(self, node):
            self.names.add(node.name)

        visit_AsyncFunctionDef = visit_FunctionDef
        visit_ClassDef = visit_FunctionDef

        def visit_Lambda(self, node):
            pass

    class Aliases(ast.NodeVisitor):
        def __init__(self):
            self.scopes = [({}, set(), "module", [])]

        def flush_deferred(self):
            deferred = self.scopes[-1][3]
            while deferred:
                batch = list(deferred)
                deferred.clear()
                for body_nodes, local_names in batch:
                    self.scopes.append(({}, local_names, "function", []))
                    for child in body_nodes:
                        self.visit(child)
                    self.flush_deferred()
                    self.scopes.pop()

        def visit_Module(self, node):
            for child in node.body:
                self.visit(child)
            self.flush_deferred()

        def visit_Name(self, node):
            for scope in reversed(self.scopes):
                bindings, local, kind, _deferred = scope
                # Class locals are visible only in that class's own body.
                if kind == "class" and scope is not self.scopes[-1]:
                    continue
                if node.id in bindings:
                    resolved[id(node)] = bindings[node.id]
                    break
                if node.id in local:
                    break

        def bind(self, target, value):
            if isinstance(target, ast.Name):
                value = resolve_alias(value)
                self.scopes[-1][0][target.id] = value
                if target.id == "fact_sources" and isinstance(value, ast.Dict):
                    source_maps.add(id(value))

        def visit_Assign(self, node):
            self.visit(node.value)
            for target in node.targets:
                self.visit(target)
                self.bind(target, node.value)

        def visit_AnnAssign(self, node):
            if node.value is not None:
                self.visit(node.value)
                self.visit(node.target)
                self.bind(node.target, node.value)

        def visit_Dict(self, node):
            self.generic_visit(node)
            for key, value in zip(node.keys, node.values):
                if isinstance(key, ast.Constant) and key.value == "fact_sources":
                    source_maps.add(id(resolve_alias(value)))

        def visit_FunctionDef(self, node):
            # Defaults and decorators execute in the enclosing scope; the body
            # executes after later module/enclosing bindings exist.
            for child in [*node.decorator_list, *node.args.defaults,
                          *(item for item in node.args.kw_defaults if item is not None)]:
                self.visit(child)
            local = LocalNames()
            for child in node.body:
                local.visit(child)
            local.names.update(arg.arg for arg in ast.walk(node.args) if isinstance(arg, ast.arg))
            self.scopes[-1][0][node.name] = node
            self.scopes[-1][3].append((node.body, local.names))

        visit_AsyncFunctionDef = visit_FunctionDef

        def visit_Lambda(self, node):
            for child in [*node.args.defaults,
                          *(item for item in node.args.kw_defaults if item is not None)]:
                self.visit(child)
            local = LocalNames()
            local.visit(node.body)
            local.names.update(arg.arg for arg in ast.walk(node.args) if isinstance(arg, ast.arg))
            self.scopes[-1][3].append(([node.body], local.names))

        def visit_ClassDef(self, node):
            for child in [*node.decorator_list, *node.bases, *node.keywords]:
                self.visit(child)
            self.scopes.append(({}, set(), "class", []))
            for child in node.body:
                self.visit(child)
            self.flush_deferred()
            self.scopes.pop()
            self.scopes[-1][0][node.name] = node

    Aliases().visit(tree)

    def display_literal(expression):
        expression = resolve_alias(expression)
        if isinstance(expression, ast.Constant):
            return isinstance(expression.value, str) and bool(WORDS.search(expression.value))
        if isinstance(expression, (ast.BinOp, ast.BoolOp, ast.JoinedStr, ast.IfExp, ast.FormattedValue)):
            return any(display_literal(child) for child in ast.iter_child_nodes(expression))
        return False  # lookup keys / input paths are not displayed text
    for node in ast.walk(tree):
        pairs = []
        if isinstance(node, ast.Dict) and id(node) not in source_maps:
            pairs = zip(node.keys, node.values)
        elif isinstance(node, ast.Assign):
            pairs = [(target.slice, node.value) for target in node.targets if isinstance(target, ast.Subscript)
                     and id(resolve_alias(target.value)) not in source_maps]
        for key, value in pairs:
            if isinstance(key, ast.Constant) and key.value in display_fields:
                if display_literal(value):
                    errors.append(f"{path.name}:{node.lineno} display literal for {key.value}")
        if isinstance(node, ast.Call) and getattr(node.func, "attr", None) == "get" and len(node.args) >= 2:
            fallback = node.args[1]
            if isinstance(fallback, ast.Constant) and isinstance(fallback.value, str) and WORDS.search(fallback.value):
                errors.append(f"reader.py:{node.lineno} text fallback; unknown must remain None")
        if isinstance(node, ast.Import):
            imports = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0:
            imports = [(node.module or "").split(".")[0]]
        else:
            imports = []
        for name in imports:
            if name not in sys.stdlib_module_names and name not in {"ddsaves", "reader", "tables"} and not (path.parent / f"{name}.py").is_file():
                errors.append(f"reader.py:{node.lineno} non-stdlib import {name}")
    return errors


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)


def shown(fact: dict) -> list[tuple[object, list]]:
    """(id, texts) of what one fact puts on the card: the fact itself, or every counter in its groups."""
    groups = fact.get("groups")
    if not groups:
        return [(fact["id"], [fact.get("value")])]
    if not isinstance(groups, list) or any(not isinstance(group, dict) or not isinstance(group.get("people"), list) for group in groups):
        raise ValueError(f"fact {fact['id']}: groups must be a list of {{label, people}}")
    counters = [(group, counter) for group in groups for counter in group["people"]]
    if not counters or any(not isinstance(counter, dict) for _, counter in counters):
        raise ValueError(f"fact {fact['id']}: a group needs counters")
    return [(counter.get("key"), [group.get("label"), counter.get("name"), counter.get("value")]) for group, counter in counters]


def _stage_verbatim_words(stage_path: Path, mode: str | None) -> set[str]:
    """Strictly opt-in verbatim text extraction from structured plaintext save headers.

    When mode is None (default for all games), returns an empty set so every displayed
    word MUST come from generated tables/i18n. Only explicitly opted-in structured
    formats (e.g. 'ds_dc_slot' for Death Stranding DC [Slot] INI) are permitted.
    """
    if not mode:
        return set()
    if mode != "ds_dc_slot":
        raise ValueError(f"unsupported verbatim_save_text mode: {mode}")
    found: set[str] = set()
    files = [stage_path] if stage_path.is_file() else sorted(p for p in stage_path.rglob("checkpoint.dat") if p.is_file())[:16]
    for fpath in files:
        try:
            total_size = fpath.stat().st_size
            with fpath.open("rb") as fh:
                hdr = fh.read(24)
                if len(hdr) < 24:
                    continue
                sizes = []
                for off in (0, 8, 16):
                    tok = hdr[off : off + 8].split(b"\x00", 1)[0]
                    if not tok or not tok.isdigit():
                        sizes = []
                        break
                    sizes.append(int(tok.decode("ascii")))
                if len(sizes) != 3:
                    continue
                meta_sz, png_sz, payload_sz = sizes
                if meta_sz <= 0 or meta_sz > 65536 or 24 + meta_sz + png_sz + payload_sz != total_size:
                    continue
                raw_meta = fh.read(meta_sz)
        except OSError:
            continue
        in_slot = False
        for line in raw_meta.decode("utf-8", errors="ignore").splitlines():
            s = line.strip()
            if s.startswith("[") and s.endswith("]"):
                in_slot = s.casefold() == "[slot]"
                continue
            if not in_slot or "=" not in s:
                continue
            key, val = s.split("=", 1)
            if key.strip().casefold() in {"title", "subtitle", "detail"}:
                decoded = urllib.parse.unquote(val.strip())
                found.update(word.casefold() for word in WORDS.findall(decoded))
    return found


def worker(reader: Path, stage: Path, root: Path) -> int:
    def audit(event, arguments):
        if event in {"socket.connect", "socket.getaddrinfo", "urllib.Request"}:
            raise OSError("Network disabled in proof gate")
    sys.addaudithook(audit)
    if os.name != "nt":
        try:
            import resource
            resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
        except (ImportError, OSError, ValueError):
            pass
    sys.path[:0] = [str(reader.parent), str(root / "plugin/py_modules"), str(root)]
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            spec = importlib.util.spec_from_file_location("contribution_reader", reader)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            output = module.read(stage)
        print(json.dumps({"card": output, "implementation": inspect.getsourcefile(module.read)}, allow_nan=False))
    except Exception as error:
        print(json.dumps({"error": f"{type(error).__name__}: {error}"}))
    return 0


def check_game(root: Path, slug: str, timeout: float, *, allow_missing_stages: bool = False) -> tuple[list[str], list[str]]:
    errors, notes = [], []
    if not SLUG.fullmatch(slug):
        return ["invalid game slug"], []
    folder = root / "games" / slug
    reader = folder / "reader.py"
    if not reader.is_file():
        return [f"{slug}: missing reader"], []
    errors.extend(static_errors(reader))
    try:
        config = json.loads((folder / "stages.json").read_text(encoding="utf-8"))
        stages = config["stages"]
        verbatim_mode = config.get("verbatim_save_text")
        if verbatim_mode is not None and verbatim_mode != "ds_dc_slot":
            return errors + [f"{slug}: unsupported verbatim_save_text mode: {verbatim_mode}"], []
        if not isinstance(stages, list) or len(stages) < 2:
            return errors + [f"{slug}: at least two ordered save stages are required"], []
        # {field: where the game's own code says what the number means}, for what no save at hand can show changing.
        by_code = config.get("proven_by_code", {})
        if not isinstance(by_code, dict) or any(not isinstance(why, str) or len(why.split()) < 3 for why in by_code.values()):
            return errors + [f"{slug}: proven_by_code needs a reason for every field"], []
        # Words may come from the game's own tables (generated here, or shipped with the plugin) and from the labels the
        # cards of all games share: "Play time", "2 h 58 min".
        shipped = root / "plugin/py_modules/ddsaves/data"
        table_paths = [*(root / "data").glob(f"{slug}*.json"), *(folder / "data").glob("*.json"),
                       *(path for path in (shipped / f"{slug}.json", shipped / "_labels.json") if path.is_file())]
        words = set()
        for path in table_paths:
            for text in strings(json.loads(path.read_text(encoding="utf-8"))):
                words.update(word.casefold() for word in WORDS.findall(text))
    except (OSError, ValueError, TypeError, KeyError) as error:
        return errors + [f"{slug}: invalid stage/table configuration: {type(error).__name__}"], []
    if allow_missing_stages and (folder / "stages" / ".gitignore").is_file():
        resolved_stages = []
        stage_schema_ok = True
        for index, stage in enumerate(stages):
            try:
                source = (folder / stage["path"]).resolve()
                source.relative_to(folder.resolve())
                resolved_stages.append(source)
            except (OSError, ValueError, TypeError, KeyError) as error:
                errors.append(f"{slug}: stage {index} {type(error).__name__}: {error}")
                stage_schema_ok = False
        if stage_schema_ok and resolved_stages and not any(path.exists() for path in resolved_stages):
            proof = folder / "proof.md"
            if not proof.is_file():
                errors.append(f"{slug}: missing proof.md")
            else:
                proof_text = proof.read_text(encoding="utf-8", errors="replace")
                if "Status: blocked." in proof_text or len(proof_text.strip()) < 40:
                    errors.append(f"{slug}: proof.md is incomplete or blocked")
            icons_path = folder / "icons.json"
            if icons_path.is_file():
                try:
                    icons = json.loads(icons_path.read_text(encoding="utf-8"))
                    if not isinstance(icons, dict) or not icons:
                        errors.append(f"{slug}: icons.json must be a non-empty object")
                except (OSError, ValueError) as error:
                    errors.append(f"{slug}: invalid icons.json: {type(error).__name__}")
            tables_path = folder / "tables.py"
            if tables_path.is_file():
                try:
                    ast.parse(tables_path.read_text(encoding="utf-8"))
                except (SyntaxError, OSError) as error:
                    errors.append(f"{slug}: invalid tables.py: {type(error).__name__}")
            notes.append(f"{slug}: 0 local stage runs (gitignored stages absent); static and schema checks completed")
            return errors, notes
    cards, others = [], []
    checks = config.get("cross_checks", [])
    if not isinstance(checks, list):
        return errors + [f"{slug}: cross_checks must be a list"], []
    # A cross check is another player, another version of the game or a moment without a run. Its card obeys the same
    # rules; only the comparison of one moment with the next is left to the stages.
    for index, stage in [*((f"stage {i}", stage) for i, stage in enumerate(stages)),
                         *((f"cross check {i}", check) for i, check in enumerate(checks))]:
        try:
            source = (folder / stage["path"]).resolve()
            source.relative_to(folder.resolve())
            if not source.exists():
                raise ValueError("missing save stage")
            with tempfile.TemporaryDirectory(prefix="continue-proof-") as temporary:
                copied = Path(temporary) / source.name
                if source.is_dir():
                    shutil.copytree(source, copied)
                else:
                    shutil.copy2(source, copied)
                stage_words = _stage_verbatim_words(copied, verbatim_mode)
                result = subprocess.run([sys.executable, "-I", str(Path(__file__).resolve()), "--worker", str(reader), str(copied), str(root)],
                                        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout)
                response = json.loads(result.stdout)
            if result.returncode or "error" in response:
                raise ValueError(response.get("error", "worker failed"))
            implementation = Path(response.get("implementation") or "").resolve()
            implementation.relative_to(root)
            if implementation != reader.resolve():
                errors.extend(static_errors(implementation))
            card = response.get("card")
            if not isinstance(card, dict) or CONTRACT - card.keys():
                raise ValueError("missing card contract keys")
            if not isinstance(card["progress"], dict) or not isinstance(card["fact_sources"], dict) or any(not isinstance(card[key], list) for key in ("facts", "proven", "unproven")):
                raise ValueError("invalid card contract types")
            if any(not isinstance(field, str) for field in card["proven"] + card["unproven"]) or not isinstance(card.get("nonmonotonic", {}), dict):
                raise ValueError("invalid proof contract types")
            displayed = [card.get(key) for key in ("place", "chapter", "objective")]
            for key in ("place", "chapter", "objective"):
                if card.get(key) and key in card["unproven"]:
                    errors.append(f"{slug}: {index} gives {key} and calls it unproven, so the card would hide it")
                if card.get(key):
                    source = key if key in card["proven"] else card["fact_sources"].get(key)
                    if not isinstance(source, str) or source not in card["proven"] or source in card["unproven"]:
                        errors.append(f"{slug}: {index} visible {key} source is not proven")
                    elif source != key and card.get(source, card["progress"].get(source)) is None:
                        errors.append(f"{slug}: {index} visible {key} source {source} is absent")
            for fact in card["facts"]:
                if not isinstance(fact, dict) or not isinstance(fact.get("id"), str):
                    errors.append(f"{slug}: {index} fact needs stable id")
                    continue
                for key, texts in shown(fact):
                    if card["fact_sources"].get(key) not in card["proven"]:
                        errors.append(f"{slug}: fact {key or fact['id']} source is not proven")
                    displayed.extend(texts)
            for text in displayed:
                if isinstance(text, str):
                    for word in WORDS.findall(text):
                        cf = word.casefold()
                        if cf not in words and cf not in stage_words:
                            errors.append(f"{slug}: displayed word absent from generated tables: {word}")
            (cards if index.startswith("stage") else others).append(card)
        except subprocess.TimeoutExpired:
            errors.append(f"{slug}: {index} timeout after {timeout:g}s")
        except (OSError, ValueError, TypeError, KeyError) as error:
            errors.append(f"{slug}: {index} {type(error).__name__}: {error}")
    fields = {field for card in cards for field in card["proven"] if isinstance(field, str)}
    if not fields:
        errors.append(f"{slug}: no proven fields; empty skeleton is not a contribution")
    elsewhere = {field for card in others for field in card["proven"] if isinstance(field, str)} - fields
    for field in sorted(by_code.keys() - fields - elsewhere):
        errors.append(f"{slug}: proven_by_code names {field}, which no card gives")
    for field in sorted(elsewhere):
        why = f"is proven by the code of the game ({by_code[field]})" if field in by_code else "is given by a cross check only"
        notes.append(f"{slug}: {field} {why}; human review needed")
    for field in sorted(fields):
        values = [card[field] if field in card else card["progress"].get(field) for card in cards]
        if field in by_code:
            notes.append(f"{slug}: {field} is proven by the code of the game ({by_code[field]}); human review needed")
        else:
            distinct = {json.dumps(value, sort_keys=True, ensure_ascii=False) for value in values if value is not None}
            optional_objective = field == "objective" and len(distinct) >= 2
            if any(value is None for value in values) and not optional_objective:
                errors.append(f"{slug}: proven field {field} absent in a stage")
            if len(distinct) < 2:
                errors.append(f"{slug}: proven field {field} never changes")
        numeric = [value for value in values if isinstance(value, (int, float)) and not isinstance(value, bool)]
        if any(later < earlier for earlier, later in zip(numeric, numeric[1:])):
            reasons = [card.get("nonmonotonic", {}).get(field) for card in cards]
            if any(isinstance(reason, str) and reason.strip() for reason in reasons):
                notes.append(f"{slug}: {field} decreases; declared nonmonotonic, human review needed")
            else:
                errors.append(f"{slug}: proven field {field} decreases")
    notes.append(f"{slug}: {len(cards)} stage runs, {len(others)} cross checks, proven {sorted(fields | elsewhere)}")
    return errors, notes


def main() -> int:
    if len(sys.argv) == 5 and sys.argv[1] == "--worker":
        return worker(*(Path(value).resolve() for value in sys.argv[2:]))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("slugs", nargs="*")
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--timeout", type=float, default=5.0)
    parser.add_argument("--allow-missing-stages", action="store_true",
                        help="When stages/.gitignore exists and no local stage files are present (CI), run static and schema checks.")
    args = parser.parse_args()
    if not 0 < args.timeout <= 60:
        parser.error("timeout must be between 0 and 60 seconds")
    root = args.root.resolve()
    slugs = args.slugs or sorted(path.name for path in (root / "games").glob("*") if path.is_dir())
    errors, notes = [], []
    for slug in slugs:
        game_errors, game_notes = check_game(root, slug, args.timeout, allow_missing_stages=args.allow_missing_stages)
        errors.extend(game_errors)
        notes.extend(game_notes)
    if not slugs:
        errors.append("No games supplied; no proof was checked")
    for message in errors:
        print("FAIL", message)
    for message in notes:
        print("INFO", message)
    print(f"Cards gate: {'FAILED' if errors else 'PASSED'} ({len(errors)} failures)")
    return bool(errors)


if __name__ == "__main__":
    raise SystemExit(main())
