"""Merge per-platform updater manifests into the single ``latest.json`` asset.

Each OS runner produces its own manifest; this runs once after both builds so
GitHub Releases gets one file covering Linux and Windows.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

INPUT_DIR = Path(sys.argv[1] if len(sys.argv) > 1 else ".")
OUTPUT = Path(sys.argv[2] if len(sys.argv) > 2 else "latest.json")

platforms: dict[str, dict[str, str]] = {}
versions: set[str] = set()
notes = ""
pub_date = ""

for path in sorted(INPUT_DIR.glob("**/latest-*.json")):
    data = json.loads(path.read_text(encoding="utf-8"))
    versions.add(data.get("version", ""))
    notes = notes or data.get("notes", "")
    pub_date = pub_date or data.get("pub_date", "")
    platforms.update(data.get("platforms", {}))
    print(f"merged {path}: {', '.join(sorted(data.get('platforms', {})))}")

if not platforms:
    raise SystemExit(f"No per-platform manifests found under {INPUT_DIR}")
if len(versions) != 1:
    raise SystemExit(f"Manifests disagree on version: {sorted(versions)} — refusing to publish")

OUTPUT.write_text(
    json.dumps(
        {
            "version": versions.pop(),
            "notes": notes,
            "pub_date": pub_date,
            "platforms": platforms,
        },
        ensure_ascii=False,
        indent=2,
    )
    + "\n",
    encoding="utf-8",
)
print(f"wrote {OUTPUT}: {', '.join(sorted(platforms))}")
