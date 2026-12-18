#!/usr/bin/env python3
"""Builds the installers in `installers/output`.

    python3 installers/build.py [deb] [arch] [windows]     with none, all three

Needs Docker, npm, ImageMagick and, for the Windows one, uv.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
OUTPUT = HERE / "output"
BUILD_DIR = HERE / ".build"
DOWNLOADS = HERE / ".downloads"
VERSION = (ROOT / "VERSION").read_text().strip()
IMAGE = "job-hunter-builder"
PROGRAM = ("VERSION", "README.md", "LICENSE.md", "launcher.py", "backend/app", "backend/requirements.txt", "prompts", "runner")
# Pinned versions and hashes: if the file changes at the source, the build stops.
PYTHON = (
    "https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip",
    "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38",
)
WEASYPRINT = (
    "https://github.com/Kozea/WeasyPrint/releases/download/v70.0/weasyprint-windows-onedir.zip",
    "ab1151f210b4e6bb7aa7a79e91a67e8ddb760094c107bfda55241b6aaefe7d53",
)


def run(*command: object, **extra) -> None:
    subprocess.run([str(c) for c in command], check=True, **extra)


def download(url: str, digest: str) -> Path:
    DOWNLOADS.mkdir(exist_ok=True)
    path = DOWNLOADS / url.rsplit("/", 1)[1]
    if not path.exists():
        print(f"Downloading {url}")
        urllib.request.urlretrieve(url, path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
        path.unlink()
        raise SystemExit(f"The hash of {url} is not the expected one.")
    return path


def copy_program(target: Path) -> None:
    """What is needed to use it, without tests or git-ignored files, and the built web app."""
    command = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", *PROGRAM]
    listing = subprocess.run(command, cwd=ROOT, capture_output=True, check=True).stdout
    for name in filter(None, listing.decode().split("\0")):
        if "/tests/" in name:
            continue
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, target / name)
    shutil.copytree(ROOT / "frontend/dist", target / "web")


def icon(target: Path, side: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    options = ["-define", "icon:auto-resize=256,64,48,32,16"] if target.suffix == ".ico" else []
    run("magick", ROOT / "brand/job_hunter_logo_mascot_only.png", "-resize", f"{side}x{side}", "-strip", *options, target)


def size_kb(folder: Path) -> int:
    return sum(f.stat().st_size for f in folder.rglob("*") if f.is_file()) // 1024


def fill_template(name: str, target: Path, **values: object) -> None:
    text = (HERE / "linux" / name).read_text("utf-8")
    for key, value in values.items():
        text = text.replace(f"@{key}@", str(value))
    target.write_text(text, "utf-8", newline="\n")


def linux_tree(root: Path) -> None:
    copy_program(root / "usr/share/job-hunter")
    for side in ("64", "128", "256"):
        icon(root / f"usr/share/icons/hicolor/{side}x{side}/apps/job-hunter.png", side)
    (root / "usr/bin").mkdir(parents=True)
    shutil.copyfile(HERE / "linux/job-hunter", root / "usr/bin/job-hunter")
    (root / "usr/share/applications").mkdir()
    for name in ("job-hunter.desktop", "job-hunter-close.desktop"):
        shutil.copyfile(HERE / "linux" / name, root / "usr/share/applications" / name)
    for path in root.rglob("*"):  # the same whatever the builder's configuration
        path.chmod(0o755 if path.is_dir() or path.parent.name == "bin" else 0o644)


def in_container(folder: Path, *command: str, system: str = "debian") -> None:
    image = f"{IMAGE}:{system}"
    run("docker", "build", "--quiet", "--target", system, "--tag", image, "-f", HERE / "Dockerfile", HERE / "linux", stdout=subprocess.DEVNULL)
    user = f"{os.getuid()}:{os.getgid()}"
    run("docker", "run", "--rm", "--network=none", "--user", user, "-e", "HOME=/tmp", "-v", f"{folder}:/work", "-w", "/work", image, *command)


def deb() -> None:
    folder = BUILD_DIR / "deb"
    root = folder / "package"
    linux_tree(root)
    control = root / "DEBIAN"
    size = size_kb(root)
    control.mkdir()
    fill_template("control", control / "control", VERSION=VERSION, SIZE=size)
    fill_template("prerm", control / "prerm")
    root.chmod(0o755)
    control.chmod(0o755)
    (control / "prerm").chmod(0o755)
    name = f"job-hunter_{VERSION}_all.deb"
    in_container(folder, "dpkg-deb", "--root-owner-group", "--build", "package", name)
    shutil.move(folder / name, OUTPUT / name)


def arch() -> None:
    folder = BUILD_DIR / "arch"
    linux_tree(folder / "tree")
    fill_template("PKGBUILD", folder / "PKGBUILD", VERSION=VERSION)
    fill_template("job-hunter.install", folder / "job-hunter.install")
    in_container(folder, "env", "PACKAGER=Job Hunter <job-hunter@localhost>", "makepkg", "--nodeps", system="arch")
    for package in folder.glob("*.pkg.tar.zst"):
        shutil.move(package, OUTPUT / package.name)


def windows() -> None:
    folder = BUILD_DIR / "windows"
    tree = folder / "tree"
    copy_program(tree)
    icon(tree / "job-hunter.ico", "256")

    python = tree / "python"
    with zipfile.ZipFile(download(*PYTHON)) as archive:
        archive.extractall(python)
    # This Python edition only looks for modules in the paths of this file.
    paths = ("python313.zip", ".", "Lib\\site-packages", "..\\runner", "..\\backend")
    (python / "python313._pth").write_text("\r\n".join(paths) + "\r\n", "ascii", newline="")
    run(
        "uv", "pip", "install", "--quiet", "--target", python / "Lib/site-packages",
        "--python-platform", "x86_64-pc-windows-msvc", "--python-version", "3.13", "--only-binary", ":all:",
        "-r", ROOT / "backend/requirements.txt", "-r", ROOT / "runner/requirements.txt",
    )  # fmt: skip

    shutil.rmtree(python / "Lib/site-packages/bin")  # terminal commands, with paths of this machine

    source = "onedir/weasyprint/_internal/"
    with zipfile.ZipFile(download(*WEASYPRINT)) as archive:
        for name in archive.namelist():
            relative = name.removeprefix(source)
            # Only Pango and what it needs: the rest is another copy of Python.
            if name.startswith(source) and (relative.startswith("etc/fonts/") or relative.startswith("lib") or relative == "zlib1.dll"):
                if name.endswith("/"):
                    continue
                (tree / "pango" / relative).parent.mkdir(parents=True, exist_ok=True)
                (tree / "pango" / relative).write_bytes(archive.read(name))
        (tree / "pango/LICENSE-WeasyPrint.txt").write_bytes(archive.read("LICENSE"))

    # With a byte order mark, makensis recognizes the encoding.
    (folder / "job-hunter.nsi").write_text((HERE / "windows/job-hunter.nsi").read_text("utf-8"), "utf-8-sig")
    name = f"JobHunter-{VERSION}-setup.exe"
    in_container(
        folder, "makensis", "-V2", f"-DVERSION={VERSION}", "-DTREE=tree", f"-DOUTPUT={name}",
        f"-DSIZE={size_kb(tree)}", "job-hunter.nsi",
    )  # fmt: skip
    shutil.move(folder / name, OUTPUT / name)


def main() -> None:
    kinds = {"deb": deb, "arch": arch, "windows": windows}
    chosen = sys.argv[1:] or list(kinds)
    if not set(chosen) <= kinds.keys():
        raise SystemExit(__doc__)
    os.umask(0o022)
    run("npm", "ci", "--silent", cwd=ROOT / "frontend")
    run("npm", "run", "build", "--silent", cwd=ROOT / "frontend")
    OUTPUT.mkdir(exist_ok=True)
    shutil.rmtree(BUILD_DIR, ignore_errors=True)
    for kind in chosen:
        print(f"== {kind}")
        kinds[kind]()
    shutil.rmtree(BUILD_DIR)
    for file in sorted(OUTPUT.iterdir()):
        print(f"{file}  {file.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
