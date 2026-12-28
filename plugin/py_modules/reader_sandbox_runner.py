"""Child side of reader_sandbox: import one ddsaves reader, run read(None), print one JSON card."""
import json
import contextlib
import os
import re
import sys

MAX_MEMORY = 512 * 1024 ** 2
MAX_OUTPUT = 2 * 1024 ** 2


def main() -> int:
    slug = sys.argv[1] if len(sys.argv) > 1 else ""
    if not re.fullmatch(r"[a-z][a-z0-9]*(?:_[a-z0-9]+)*", slug):
        sys.stdout.write(json.dumps({"error": "invalid reader slug"}))
        return 2
    try:
        import resource
        resource.setrlimit(resource.RLIMIT_AS, (MAX_MEMORY, MAX_MEMORY))
    except (ImportError, OSError, ValueError):
        pass
    sys.dont_write_bytecode = True
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    try:
        # Discard import/read logging without accumulating it. Parent pipe budgets
        # also cover native writes that bypass Python's stream redirection.
        with open(os.devnull, "w", encoding="utf-8") as quiet, \
                contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet):
            import importlib
            module = importlib.import_module(f"ddsaves.{slug}")
            card = module.read(None)
            payload = json.dumps(card, ensure_ascii=False, default=str, allow_nan=False).encode("utf-8")
    except Exception as error:  # the reader's failure is reported, never the traceback of the host
        msg = type(error).__name__ if isinstance(error, OSError) else f"{type(error).__name__}: {error}"[:300]
        payload = json.dumps({"error": msg}).encode("ascii")
    if len(payload) > MAX_OUTPUT:
        payload = b'{"error":"reader output exceeds the sandbox limit"}'
    sys.stdout.buffer.write(payload)
    sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
