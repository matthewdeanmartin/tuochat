"""Fail when a built wheel or sdist is missing a file that git tracks under tuochat/.

Usage: python scripts/check_dist.py DIST_DIR
"""

from __future__ import annotations

import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def tracked_package_files() -> set[str]:
    """Return the package files git knows about, including new ones not yet committed."""
    command = ["git", "ls-files", "--cached", "--others", "--exclude-standard", "tuochat"]
    listed = subprocess.run(command, cwd=ROOT, check=True, capture_output=True, text=True).stdout.splitlines()
    return {name for name in listed if (ROOT / name).is_file()}


def archive_files(path: Path) -> set[str]:
    """Return the file names in a wheel, or in an sdist without its top folder."""
    if path.suffix == ".whl":
        with zipfile.ZipFile(path) as wheel:
            return set(wheel.namelist())
    with tarfile.open(path) as sdist:
        return {name.split("/", 1)[1] for name in sdist.getnames() if "/" in name}


def main() -> int:
    """Check every archive in the given folder."""
    dist = Path(sys.argv[1])
    archives = [*dist.glob("*.whl"), *dist.glob("*.tar.gz")]
    if len(archives) < 2:
        print(f"Expected a wheel and an sdist in {dist}, found {len(archives)} archive(s).")
        return 1
    expected = tracked_package_files()
    failed = False
    for archive in archives:
        missing = sorted(expected - archive_files(archive))
        failed = failed or bool(missing)
        print(f"{archive.name}: {'MISSING ' + ', '.join(missing) if missing else 'all package files present'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
