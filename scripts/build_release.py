"""Build a clean distributable QuickBlast add-on zip archive."""

import os
import zipfile


ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADDON_DIR = os.path.join(ROOT_DIR, "quickblast")
DIST_DIR = os.path.join(ROOT_DIR, "dist")
VERSION = "1.0.0"
ZIP_NAME = f"QuickBlast-v{VERSION}.zip"


def build():
    os.makedirs(DIST_DIR, exist_ok=True)
    out_zip = os.path.join(DIST_DIR, ZIP_NAME)
    file_count = 0
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for dirpath, dirnames, filenames in os.walk(ADDON_DIR):
            dirnames[:] = [d for d in dirnames if d not in ("__pycache__", ".git", ".pytest_cache")]
            for fname in sorted(filenames):
                if fname.endswith((".pyc", ".pyo", "~")):
                    continue
                full_path = os.path.join(dirpath, fname)
                rel_path = os.path.relpath(full_path, ROOT_DIR).replace("\\", "/")
                zf.write(full_path, rel_path)
                file_count += 1
    print(f"Built {out_zip} ({file_count} files, {os.path.getsize(out_zip)} bytes)")
    return out_zip


if __name__ == "__main__":
    build()
