"""Create a GitHub-Release-style ChronoGlass win64 zip + sha256 sidecar."""
from __future__ import annotations

import argparse
import hashlib
import json
import zipfile
from pathlib import Path


EXCLUDE = {"data", "logs", "updates", "downloads"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", required=True)
    parser.add_argument("--version", required=True)
    parser.add_argument("--out-dir", default="packaging/update_assets")
    args = parser.parse_args()
    dist = Path(args.dist)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)
    exe = dist / "ChronoGlass.exe"
    if not exe.is_file():
        raise SystemExit(f"missing exe: {exe}")
    asset = out / f"ChronoGlass-{args.version}-win64.zip"
    with zipfile.ZipFile(asset, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(dist.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(dist)
            if relative.parts and relative.parts[0].lower() in EXCLUDE:
                continue
            archive.write(path, relative.as_posix())
    digest = hashlib.sha256(asset.read_bytes()).hexdigest()
    sidecar = asset.with_name(asset.name + ".sha256")
    sidecar.write_text(f"{digest}  {asset.name}\n", encoding="ascii")
    info = {
        "name": asset.name,
        "version": args.version,
        "size": asset.stat().st_size,
        "sha256": digest,
        "path": str(asset),
        "sidecar": str(sidecar),
    }
    (out / f"ChronoGlass-{args.version}-release.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(info, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
