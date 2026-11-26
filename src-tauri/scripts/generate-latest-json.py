"""Build the static ``latest.json`` consumed by the Tauri desktop updater.

Runs after ``tauri build`` on a tagged release. Reads the signed updater
artifacts (``*.sig``) and emits a manifest beside them. Desktop builds only.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path


def platform_for(filename: str) -> str | None:
    """Map an artifact filename to a Tauri updater platform key."""
    name = filename.lower()
    arch = "aarch64" if "aarch64" in name or "arm64" in name else "x86_64"
    if ".appimage" in name:
        return f"linux-{arch}"
    if name.endswith(".exe") or ".msi" in name:
        return f"windows-{arch}"
    return None


def main() -> None:
    bundle_root = Path(sys.argv[1] if len(sys.argv) > 1 else "target/release/bundle")
    version = os.environ["UPDATE_VERSION"].lstrip("v")
    tag = os.environ.get("UPDATE_TAG") or f"v{version}"
    repository = os.environ.get("GITHUB_REPOSITORY") or "BettrOrign/Suhbatdosh"
    base_url = f"https://github.com/{repository}/releases/download/{tag}"

    # NSIS (.exe) is preferred over MSI on Windows: it matches the configured
    # current-user installMode and handles self-update more reliably.
    candidates: dict[str, list[tuple[int, Path, Path]]] = {}
    for signature_path in sorted(bundle_root.glob("**/*.sig")):
        artifact = signature_path.with_suffix("")
        if not artifact.is_file():
            continue
        key = platform_for(artifact.name)
        if not key:
            continue
        name = artifact.name.lower()
        priority = 0 if name.endswith(".exe") else 1 if ".msi" in name else 2
        candidates.setdefault(key, []).append((priority, artifact, signature_path))

    platforms: dict[str, dict[str, str]] = {}
    for key, entries in candidates.items():
        _, artifact, signature_path = min(entries, key=lambda item: item[0])
        platforms[key] = {
            "signature": signature_path.read_text(encoding="utf-8").strip(),
            "url": f"{base_url}/{urllib.parse.quote(artifact.name)}",
        }

    if not platforms:
        raise SystemExit(
            f"No signed updater artifacts found under {bundle_root}. "
            "Set TAURI_SIGNING_PRIVATE_KEY before `tauri build`."
        )

    manifest = {
        "version": version,
        "notes": os.environ.get("UPDATE_NOTES") or f"Suhbatdosh desktop {version}",
        "pub_date": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "platforms": platforms,
    }
    output = bundle_root / (os.environ.get("UPDATE_MANIFEST_NAME") or "latest.json")
    output.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {output} for {version}: {', '.join(sorted(platforms))}")


if __name__ == "__main__":
    main()
