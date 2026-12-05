import hashlib
import json
import os
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
SOURCES = HERE / "addons"
OUT = HERE / "dist" / "addons"
REPO = HERE / "addons-repo"
CYBER_MOD = HERE / "mods" / "cyberpunk"
CYBER_FILES = (
    "bin/x64/plugins/cyber_engine_tweaks/mods/FollowTheLyrics/init.lua",
    "bin/x64/plugins/cyber_engine_tweaks/mods/FollowTheLyrics/glyphs.lua",
    "archive/pc/mod/FollowTheCyber.archive",
)
RELEASES = "https://github.com/War3l/FollowTheLyrics-Addons/releases/download"
STAMP = (2026, 1, 1, 0, 0, 0)
VERIFIED = ["War3l", "ValleryJS"]


def add(z, name, data):
    info = zipfile.ZipInfo(name, STAMP)
    info.compress_type = zipfile.ZIP_DEFLATED
    info.external_attr = 0o644 << 16
    z.writestr(info, data)


def files_of(folder, manifest):
    out = {"manifest.json": None}
    for path in sorted(folder.rglob("*")):
        rel = path.relative_to(folder).as_posix()
        if (
            path.is_file()
            and rel != "manifest.json"
            and "__pycache__" not in rel
        ):
            out[rel] = path.read_bytes()
    if manifest.get("integration") == "cyberpunk-2077":
        for rel in CYBER_FILES:
            out[f"game/{rel}"] = (CYBER_MOD / rel).read_bytes()
    return out


def build(folder):
    manifest = json.loads((folder / "manifest.json").read_text("utf-8"))
    listing = manifest.pop("listing", {})
    name = f"{manifest['id']}-{manifest['version']}.zip"
    OUT.mkdir(parents=True, exist_ok=True)
    target = OUT / name
    files = files_of(folder, manifest)
    files["manifest.json"] = (
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
    ).encode("utf-8")
    with zipfile.ZipFile(target, "w") as z:
        for rel in sorted(files):
            add(z, rel, files[rel])
    digest = hashlib.sha256(target.read_bytes()).hexdigest()
    entry = {
        "id": manifest["id"],
        "name": manifest["name"],
        "version": manifest["version"],
        "type": manifest.get("type", "ftl"),
        "author": manifest.get("author", ""),
        "description": manifest.get("description", ""),
        "download_url": f"{RELEASES}/{name[:-4]}/{name}",
        "sha256": digest,
    }
    if manifest.get("integration"):
        entry["integration"] = manifest["integration"]
    entry.update(listing)
    print(f"OK : {target.relative_to(HERE)}  sha256 {digest[:12]}…")
    return entry, target


def main():
    entries, local = [], []
    for folder in sorted(SOURCES.iterdir()):
        if (folder / "manifest.json").is_file():
            entry, path = build(folder)
            entries.append(entry)
            local.append(
                dict(
                    entry,
                    download_url=path.as_uri(),
                    image="",
                )
            )
    verified = {"users": VERIFIED}
    (OUT / "catalog.json").write_text(
        json.dumps({"addons": local}, indent=2, ensure_ascii=False) + "\n",
        "utf-8",
    )
    (OUT / "verified.json").write_text(json.dumps(verified, indent=2) + "\n")
    if REPO.is_dir():
        (REPO / "catalog.json").write_text(
            json.dumps({"addons": entries}, indent=2, ensure_ascii=False)
            + "\n",
            "utf-8",
        )
        print(f"OK : {(REPO / 'catalog.json').relative_to(HERE)}")
    print(
        "Test local : FTL_ADDONS_CATALOG="
        + os.path.relpath(OUT / "catalog.json", HERE)
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
