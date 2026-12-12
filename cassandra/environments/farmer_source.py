"""Snapshot a saved script from The Farmer Was Replaced for inspection."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    """Copy a complete saved script without modifying the game save."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("save_dir", type=Path, help="game save folder containing the script")
    parser.add_argument("destination", type=Path, help="new path for the source snapshot")
    parser.add_argument("--script", default="main.py", help="Python filename within the save folder")
    args = parser.parse_args(argv)
    script = Path(args.script)
    if script.name != args.script or script.suffix.lower() != ".py":
        parser.error("--script must be a Python filename within the save folder")

    source = args.save_dir / script
    try:
        contents = source.read_bytes()
        lines = contents.decode("utf-8-sig").splitlines()
        args.destination.parent.mkdir(parents=True, exist_ok=True)
        with args.destination.open("xb") as stream:
            stream.write(contents)
    except (OSError, UnicodeError) as exc:
        parser.error(str(exc))

    print(json.dumps({
        "source": str(source),
        "snapshot": str(args.destination),
        "lines": len(lines),
        "sha256": hashlib.sha256(contents).hexdigest(),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
