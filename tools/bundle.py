"""Package a checked static tree. Stage into a new directory, never the live site."""

import argparse
import hashlib
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile

from tools import check_site


def verify(site):
    prior = check_site.SITE
    try:
        check_site.SITE = site
        if check_site.main():
            raise ValueError("Invalid portal")
    finally:
        check_site.SITE = prior


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def package(site, target):
    verify(site)
    target.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as archive:
        for p in sorted(site.rglob("*")):
            if p.is_file() and p.suffix != ".md":
                if p.is_symlink():
                    raise ValueError("Symlink in site")
                archive.write(p, p.relative_to(site).as_posix())
    sha = digest(target)
    target.with_suffix(".sha256").write_text(f"{sha}  {target.name}\n", encoding="ascii")
    return sha


def stage(bundle, sha, target):
    if digest(bundle) != sha or target.exists():
        raise ValueError("Digest mismatch or target exists")
    with TemporaryDirectory(dir=target.parent) as folder, ZipFile(bundle) as z:
        site = Path(folder) / "site"
        if sum(row.file_size for row in z.infolist()) > 64_000_000:
            raise ValueError("Bundle exceeds limit")
        for row in z.infolist():
            name = row.filename
            if not re.fullmatch(
                r"(?:[a-z0-9_-]+/)*(?:[a-zA-Z0-9_-]+\.(?:html|json|ics|xml|js|css)|\.nojekyll)",
                name,
            ):
                raise ValueError("Invalid bundle path")
            path = site / name
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(z.read(row))
        verify(site)
        site.rename(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--site", type=Path, default=Path("docs"))
    parser.add_argument("--stage", type=Path)
    parser.add_argument("--sha256")
    args = parser.parse_args()
    if args.stage:
        stage(args.bundle, args.sha256, args.stage)
    else:
        print(package(args.site, args.bundle))
