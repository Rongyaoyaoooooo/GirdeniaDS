"""Fetch the pinned LLVM backend into the ignored local build directory."""
import hashlib
from io import BytesIO
from pathlib import Path, PurePosixPath
import sys
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parents[2]
URL = ("https://files.pythonhosted.org/packages/19/0c/"
       "8f5a37a65fc9b7b17408508145edd5f86263ad69c19d3574e818f533a0eb/"
       "llvmlite-0.46.0-cp311-cp311-win_amd64.whl")
SHA256 = "e8b10bc585c58bdffec9e0c309bb7d51be1f2f15e169a4b4d42f2389e431eb93"


def main():
    if sys.platform != "win32" or sys.version_info[:2] != (3, 11):
        raise RuntimeError("This pinned backend requires 64-bit CPython 3.11 on Windows")
    data = urllib.request.urlopen(URL, timeout=60).read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise RuntimeError("LLVM backend wheel hash mismatch")
    output = ROOT / "android64/build/python"
    output.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(BytesIO(data)) as archive:
        for info in archive.infolist():
            path = PurePosixPath(info.filename)
            if path.is_absolute() or ".." in path.parts or ":" in info.filename:
                raise RuntimeError("Unsafe backend archive entry")
        archive.extractall(output)
    print(f"Verified llvmlite 0.46.0 / LLVM 20.1.8 in {output}")


if __name__ == "__main__":
    main()
