"""Regenerate tests/mcp_tool_manifest.json from the engine's JustAMCP tool sources.

Usage:
    python scripts/gen_manifest.py --engine-dir <path-to-blazium-checkout>

The engine directory is the root of a Blazium checkout that contains
modules/justamcp/tools/*.cpp. Every add_schema("<name>") call is attributed to
the most recent current_category = "<name>" marker seen in the same file, or to
"meta" when no marker has been seen yet.
"""

import argparse
import json
import re
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_DIR = SCRIPT_DIR.parent
OUT = PROJECT_DIR / "tests" / "mcp_tool_manifest.json"

CATEGORY_RE = re.compile(r'current_category\s*=\s*"([^"]+)"')
SCHEMA_RE = re.compile(r'add_schema\("([^"]+)"')

# Schemas inside these preprocessor guards are only registered when the optional
# module is compiled in, so the default test build does not expose them.
OPTIONAL_GUARDS = frozenset({
    "MODULE_MULTIUSER_EDITOR_ENABLED",
    "MODULE_AI_CONTEXT_ENABLED",
    "MODULE_AI_CONTROLLER_ENABLED",
    "MODULE_LLAMA_CPP_ENABLED",
    "MODULE_SHERPA_ONNX_ENABLED",
})


def collect(tools_dir: Path) -> dict:
    manifest: dict[str, list[str]] = {}
    for cpp in sorted(tools_dir.glob("*.cpp")):
        category = ""
        # One entry per open #if/#ifdef: True when that block is an optional guard.
        guard_stack: list[bool] = []
        for line in cpp.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if stripped.startswith("#ifdef ") or stripped.startswith("#ifndef ") or stripped.startswith("#if "):
                guard_stack.append(stripped.split()[1] in OPTIONAL_GUARDS)
            elif stripped.startswith("#endif") and guard_stack:
                guard_stack.pop()
            match = CATEGORY_RE.search(line)
            if match:
                category = match.group(1)
            match = SCHEMA_RE.search(line)
            if match and not any(guard_stack):
                key = category or "meta"
                bucket = manifest.setdefault(key, [])
                if match.group(1) not in bucket:
                    bucket.append(match.group(1))
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine-dir", required=True, type=Path)
    parser.add_argument("--manifest", type=Path, default=OUT, help="Path to manifest JSON file")
    parser.add_argument("--check", action="store_true", help="Fail if the committed manifest differs")
    args = parser.parse_args()

    tools_dir = args.engine_dir / "modules" / "justamcp" / "tools"
    if not tools_dir.is_dir():
        print(f"error: {tools_dir} does not exist")
        return 1

    manifest = collect(tools_dir)
    total = sum(len(v) for v in manifest.values())
    print(f"categories={len(manifest)} tools={total}")

    rendered = json.dumps(manifest, indent=2) + "\n"
    if args.check:
        current = args.manifest.read_text(encoding="utf-8") if args.manifest.exists() else ""
        if current != rendered:
            print(f"error: {args.manifest} is out of date; rerun without --check")
            return 1
        print("manifest is up to date")
        return 0

    args.manifest.write_text(rendered, encoding="utf-8")
    print(f"wrote {args.manifest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
