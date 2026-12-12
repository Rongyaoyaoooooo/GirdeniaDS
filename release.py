"""Check the reviewed file list and export a deterministic source-only archive."""
import argparse
import ast
import hashlib
from pathlib import Path
import re
import zipfile
from xml.etree import ElementTree

root = Path(__file__).resolve().parent
index = root / "SOURCE.sha256"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--zip", type=Path, help="New ZIP outside this source tree")
args = parser.parse_args()
allowed = {".py", ".cpp", ".h", ".inc", ".S", ".java", ".xml", ".ld", ".md", ".txt", ".patch"}
special = {"LICENSE", ".gitignore", ".gitattributes"}
files = {}
for line in index.read_text("utf8").splitlines():
    sha, name = line.split("  ", 1)
    p = root / name
    if not p.resolve().is_relative_to(root) or p.is_symlink() or p.relative_to(root).as_posix() != name or ".." in p.parts:
        raise SystemExit("Unsafe path: " + name)
    if name in files or "build" in p.parts or (name not in special and p.suffix not in allowed):
        raise SystemExit("Not approved for export: " + name)
    raw = p.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(raw).hexdigest() != sha:
        raise SystemExit("Unreviewed change: " + name)
    text = raw.decode("utf8")
    if "\0" in text or (name != "release.py" and re.search(r"-----BEGIN .*PRIVATE KEY|[A-Za-z]:[\\/]Users[\\/]|GIT binary patch", text)):
        raise SystemExit("Sensitive or binary content: " + name)
    if p.suffix == ".py":
        ast.parse(text, filename=name)
    if p.suffix == ".xml":
        ElementTree.fromstring(text)
    files[name] = raw
for name in ("README.md", "NOTICE.md", "LICENSE", "LICENSES/Tango-MIT.txt",
             "LICENSES/SSE2NEON-MIT.txt", "patches/rgdds.patch", "prepare.py", "build_local.py"):
    if name not in files:
        raise SystemExit("Missing " + name)
files[index.name] = index.read_bytes().replace(b"\r\n", b"\n")
print("Verified source files:", len(files))
if args.zip:
    if args.zip.resolve().is_relative_to(root):
        parser.error("Write archives outside the source tree")
    with zipfile.ZipFile(args.zip, "x") as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo("GirdeniaDS/" + name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    print("SHA256", hashlib.sha256(args.zip.read_bytes()).hexdigest())

