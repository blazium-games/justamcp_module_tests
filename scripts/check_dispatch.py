"""Verify that every add_schema("<name>") in JustAMCP tools has a dispatch handler."""

import argparse
import re
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--engine-dir",
        type=Path,
        default=Path(__file__).resolve().parents[2] / "blazium",
        help="Path to the Blazium engine checkout",
    )
    args = parser.parse_args()

    tools_dir = args.engine_dir / "modules" / "justamcp" / "tools"
    if not tools_dir.is_dir():
        print(f"error: {tools_dir} does not exist")
        return 1

    schemas: list[str] = []
    dispatched: set[str] = set()
    for cpp in sorted(tools_dir.glob("*.cpp")):
        text = cpp.read_text(encoding="utf-8", errors="replace")
        schemas.extend(re.findall(r'add_schema\("([^"]+)"', text))
        dispatched.update(re.findall(r'(?:internal_name|p_tool_name)\s*==\s*"([^"]+)"', text))
        dispatched.update(re.findall(r'dispatch_table\.insert\("([^"]+)"', text))

    unique_schemas = list(dict.fromkeys(schemas))
    missing = [s for s in unique_schemas if s not in dispatched]
    print(f"schemas={len(unique_schemas)} dispatched={len(dispatched)} missing={len(missing)}")
    for name in missing:
        print(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
