#!/usr/bin/env python3
"""Build and optionally install the Recall Raters Anki add-on archive."""
import argparse
import json
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


def kill_anki_process():
    """
    Terminates any running Anki application process cross-platform (macOS, Windows, Linux).
    Prevents file lock conflicts and ensures updated add-on files take effect on next launch.
    """
    print("🔪 Checking for running Anki processes to terminate...")
    try:
        if sys.platform == "darwin":
            # On macOS, attempt exact-name termination first, then case-insensitive fallback
            result = subprocess.run(["pkill", "-x", "Anki"], capture_output=True)
            if result.returncode == 0:
                print("   Stopped running Anki instance on macOS.")
            else:
                subprocess.run(["pkill", "-i", "anki"], capture_output=True)
        elif sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/IM", "anki.exe"], capture_output=True)
        else:
            subprocess.run(["pkill", "-f", "anki"], capture_output=True)
    except Exception as err:
        # Process cleanup is best-effort so packaging/install can continue if Anki is not running
        print(f"   Warning: Unable to terminate Anki process automatically: {err}")


def get_default_anki_addons_dir() -> Path:
    """Return the OS-specific default Anki addons21 directory."""
    home = Path.home()
    if sys.platform == "darwin":
        return home / "Library" / "Application Support" / "Anki2" / "addons21"
    if sys.platform == "win32":
        appdata = os.getenv("APPDATA")
        if appdata:
            return Path(appdata) / "Anki2" / "addons21"
        return home / "AppData" / "Roaming" / "Anki2" / "addons21"
    return home / ".local" / "share" / "Anki2" / "addons21"


def parse_args():
    """Configure and parse CLI arguments for build/install options."""
    parser = argparse.ArgumentParser(
        description="Build and optionally install the Recall Raters Anki add-on."
    )
    parser.add_argument(
        "-i", "--install",
        action="store_true",
        help="Automatically copy add-on files to default local system Anki addons21 folder."
    )
    parser.add_argument(
        "--install-dir",
        type=str,
        default=None,
        help="Custom target directory path to install add-on (e.g. '/path/to/Anki2/addons21')."
    )
    parser.add_argument(
        "-k", "--kill",
        action="store_true",
        default=True,
        help="Kill any running Anki application instance prior to installation (default: True)."
    )
    parser.add_argument(
        "--no-kill",
        action="store_false",
        dest="kill",
        help="Do not terminate running Anki application instance during installation."
    )
    return parser.parse_args()


def validate_source(src_dir: Path):
    """Fail fast if required add-on files or mandatory manifest.json keys are missing."""
    if not src_dir.exists():
        print(f"Error: Source directory not found at {src_dir}", file=sys.stderr)
        sys.exit(1)

    for req_file in ("__init__.py", "manifest.json", "config.json"):
        if not (src_dir / req_file).exists():
            print(f"Error: Required file '{req_file}' missing from {src_dir}", file=sys.stderr)
            sys.exit(1)

    manifest_path = src_dir / "manifest.json"
    try:
        with open(manifest_path, "r", encoding="utf-8") as f:
            manifest_data = json.load(f)
        # Anki's AddonManager strictly requires 'package' (subfolder name) and 'name' (display title)
        missing_keys = [k for k in ("package", "name") if not manifest_data.get(k)]
        if missing_keys:
            print(f"Error: manifest.json is missing required Anki keys: {missing_keys}", file=sys.stderr)
            sys.exit(1)
    except Exception as err:
        print(f"Error: Failed to read/parse manifest.json: {err}", file=sys.stderr)
        sys.exit(1)


def build_archive(src_dir: Path, dist_dir: Path) -> Path:
    """Create dist/recall_raters.ankiaddon with source files placed at the zip root."""
    dist_dir.mkdir(parents=True, exist_ok=True)
    output_archive = dist_dir / "recall_raters.ankiaddon"

    print("📦 Building Anki Add-on package...")
    print(f"  Source: {src_dir}")
    print(f"  Destination: {output_archive}")

    with zipfile.ZipFile(output_archive, "w", zipfile.ZIP_DEFLATED) as zipf:
        for root, dirs, files in os.walk(src_dir):
            # AnkiWeb rejects archives containing __pycache__, so prune cache directories in place
            dirs[:] = [d for d in dirs if d != "__pycache__"]
            for file in files:
                if file.endswith(".pyc") or file.startswith("."):
                    continue
                full_path = Path(root) / file
                arc_name = full_path.relative_to(src_dir)
                print(f"  Adding to zip: {arc_name}")
                zipf.write(full_path, arc_name)

    print(f"✅ Successfully built Anki Add-on package: {output_archive}")
    print(f"   Size: {output_archive.stat().st_size} bytes\n")
    return output_archive


def resolve_target_addons_dir(args):
    """Return the resolved addons21 target directory when installation was requested, else None."""
    if args.install_dir:
        return Path(args.install_dir).expanduser().resolve()
    if args.install:
        return get_default_anki_addons_dir()
    return None


def install_addon(src_dir: Path, dist_dir: Path, target_addons_dir: Path, kill_running: bool):
    """Replace the installed add-on folder while preserving user settings and calibration logs."""
    if kill_running:
        kill_anki_process()

    addon_dest_dir = target_addons_dir / "recall_raters"
    print("🚚 Installing add-on to target directory...")
    print(f"   Target path: {addon_dest_dir}")
    target_addons_dir.mkdir(parents=True, exist_ok=True)

    # Anki keeps saved settings in meta.json and add-on data in user_files/ inside this folder.
    # Stash both before removing the old folder so reinstalls never reset settings or wipe the log.
    preserved = {}
    if addon_dest_dir.exists():
        for keep in ("meta.json", "user_files"):
            item = addon_dest_dir / keep
            if item.exists():
                stash = dist_dir / f".preserve_{keep}"
                if stash.exists():
                    shutil.rmtree(stash) if stash.is_dir() else stash.unlink()
                shutil.move(str(item), str(stash))
                preserved[keep] = stash
        shutil.rmtree(addon_dest_dir)

    shutil.copytree(src_dir, addon_dest_dir, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))

    for keep, stash in preserved.items():
        shutil.move(str(stash), str(addon_dest_dir / keep))
        print(f"   Preserved {keep}")
    print(f"✨ Successfully installed Recall Raters to: {addon_dest_dir}")
    print("👉 Launch Anki to activate the updated add-on.")


def main():
    """Package Recall Raters into a .ankiaddon archive and optionally install it locally."""
    args = parse_args()
    repo_root = Path(__file__).resolve().parent.parent
    src_dir = repo_root / "src" / "recall_raters"
    dist_dir = repo_root / "dist"

    validate_source(src_dir)
    build_archive(src_dir, dist_dir)

    target_addons_dir = resolve_target_addons_dir(args)
    if target_addons_dir:
        install_addon(src_dir, dist_dir, target_addons_dir, args.kill)


if __name__ == "__main__":
    main()
