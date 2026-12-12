"""Assemble pinned sources outside the release tree. Never download game data."""
from pathlib import Path
import argparse
import subprocess
import shutil

HERE = Path(__file__).resolve().parent
PORT = "422fd9fa764c880949e47402b46df270d77fcba5"
DECOMP = "bddb9d36a60ef712d8805583c31c4d77381b5fbb"
SIMD = "2272251cc3ad9cba8b8c47c4065811cfb396b802"


def git(where, *args):
    subprocess.run(["git", "-C", where, *args], check=True)


def checkout(where, repo, revision, local):
    where.mkdir(parents=True, exist_ok=True)
    git(where, "init", "-q")
    if local:
        objects = subprocess.check_output(["git","-C",local,"rev-parse","--path-format=absolute","--git-path","objects"],encoding="utf8")
        (where/".git/objects/info/alternates").write_text(objects.strip()+"\n", encoding="utf8",newline="\n")
    git(where, "config", "core.autocrlf", "false")
    if not local:
        git(where, "fetch", "-q", "--depth=1", "https://github.com/" + repo + ".git", revision)
    # Read only the inputs for this port. Offline mirrors may be sparse.
    if local and revision in (PORT, SIMD):
        paths = ["LICENSE", "sse2neon.h"] if revision == SIMD else [
            "LICENSE", "CREDITS.md", "port/cmake", "port/decomp_patches", "port/docs",
            "port/hal", "port/ntr", "port/tests", "port/tools"]
        git(where, "checkout", "-q", revision, "--", *paths)
        git(where, "update-ref", "--no-deref", "HEAD", revision)
    else:
        git(where, "checkout", "-q", "--detach", revision)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--local", type=Path, help="Parent of existing sm64ds-pc-port and sse2neon checkouts")
    args = parser.parse_args()
    work = args.directory.resolve()
    if work.is_relative_to(HERE) or work.exists():
        parser.error("Choose a new directory outside the source kit")
    local = args.local.resolve() if args.local else None
    old = local / "sm64ds-pc-port" if local else None
    root = work / "port-src"
    checkout(root, "tangosdev/sm64ds-pc-port", PORT, old)
    checkout(root / "decomp", "tangosdev/sm64ds-decomp", DECOMP, old / "decomp" if old else None)
    checkout(work / "sse2neon", "DLTcollab/sse2neon", SIMD, local / "sse2neon" if local else None)
    patch = HERE / "patches/rgdds.patch"
    git(root, "apply", "--check", patch)
    git(root, "apply", patch)
    shutil.copytree(HERE / "android64", root / "android64",
                    ignore=shutil.ignore_patterns("build", "__pycache__", "*.pyc"))
    shutil.copytree(HERE / "manifests", root / "manifests")
    for manifest in (root / "manifests").glob("*.txt"):
        for name in manifest.read_text(encoding="utf8").splitlines():
            if not (root / name).is_file():
                raise FileNotFoundError(name)
    print("Prepared", root)


if __name__ == "__main__":
    main()
