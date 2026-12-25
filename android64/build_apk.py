"""Package the verified native BOOT/title engine for the RG DDS dual screens."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import zipfile

from build import NDK_DEFAULT, ROOT, run


def relative(path):
    return os.path.relpath(path, ROOT)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ndk", type=Path, default=NDK_DEFAULT)
    args = parser.parse_args()
    workspace = ROOT.parent.parent
    sdk = Path(os.environ["ANDROID_BUILD_TOOLS"])
    android_jar = Path(os.environ["ANDROID_JAR"])
    output = ROOT / "android64/build/apk-audio"
    output.mkdir(parents=True, exist_ok=True)
    for folder in ["classes", "dex", "generated", "lib/arm64-v8a"]:
        (output / folder).mkdir(parents=True, exist_ok=True)
    engine_manifest = json.loads((ROOT / "android64/build/ilp32/court-build.json").read_text(encoding="utf-8"))
    if not engine_manifest["linked"] or engine_manifest["fast"]:
        raise ValueError("Build a paced courtyard worker first")
    native_engine = ROOT / engine_manifest["binary"]
    if hashlib.sha256(native_engine.read_bytes()).hexdigest() != engine_manifest["sha256"]:
        raise ValueError("Native engine differs from its build manifest")
    library = output / "lib/arm64-v8a/libsm64ds_worker.so"
    shutil.copy2(native_engine, library)

    resources = output / "resources.zip"
    unsigned = output / "unsigned.apk"
    run([sdk / "aapt2.exe", "compile", "--dir", "android64/app/res", "-o", relative(resources)])
    run([sdk / "aapt2.exe", "link", "-I", relative(android_jar), "--manifest",
         "android64/app/AndroidManifest.xml", "--java", relative(output / "generated"),
         "-o", relative(unsigned), relative(resources)])
    java_files = [ROOT / "android64/app/java/org/girdeniads/rgdds/MainActivity.java",
                  output / "generated/org/girdeniads/rgdds/R.java"]
    run(["javac", "-J-Xmx192m", "-J-XX:+UseSerialGC", "-encoding", "UTF-8", "--release", "11", "-classpath", android_jar,
         "-d", output / "classes", *java_files], log=output / "java-build.log")
    classes = sorted((output / "classes").rglob("*.class"))
    run(["java", "-Xmx192m", "-XX:+UseSerialGC", "-cp", sdk / "lib/d8.jar", "com.android.tools.r8.D8", "--min-api", "30",
         "--lib", android_jar, "--output", output / "dex", *classes])
    with zipfile.ZipFile(unsigned, "a", compression=zipfile.ZIP_DEFLATED) as package:
        from home_card import add_card
        add_card(package, "SM64DS", "org.girdeniads.rgdds", "local.rgdds.sm64ds.nativepreview")
        package.write(output / "dex/classes.dex", "classes.dex")
        package.write(library, "lib/arm64-v8a/libsm64ds_worker.so")
        package.write(ROOT / "LICENSE", "assets/licenses/sm64ds-port-MIT.txt")
        package.write(ROOT.parent / "sse2neon/LICENSE", "assets/licenses/sse2neon-MIT.txt")

    # Local development key only. Never publish the build directory.
    key = ROOT / "android64/build/apk/local-debug.p12"
    key.parent.mkdir(parents=True, exist_ok=True)
    if not key.is_file():
        run(["keytool", "-genkeypair", "-keystore", key, "-storetype", "PKCS12",
             "-storepass", "android", "-keypass", "android", "-alias", "localdebug",
             "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
             "-dname", "CN=RG DDS Native Development"])
    aligned = output / "aligned.apk"
    apk = output / "GirdeniaDS-local.apk"
    run([sdk / "zipalign.exe", "-P", "16", "-f", "4", relative(unsigned), relative(aligned)])
    run(["java", "-Xmx192m", "-XX:+UseSerialGC", "-jar", sdk / "lib/apksigner.jar", "sign", "--ks", key,
         "--ks-key-alias", "localdebug", "--ks-pass", "pass:android",
         "--v4-signing-enabled", "false", "--out", apk, aligned])
    signature = run(["java", "-Xmx192m", "-XX:+UseSerialGC", "-jar", sdk / "lib/apksigner.jar", "verify", "--verbose", apk])
    (output / "signature-verification.txt").write_text(signature, encoding="utf-8")
    manifest = {
        "package": "org.girdeniads.rgdds",
        "abi": "arm64-v8a",
        "stage": "Selected level entries and camera routes tested on RG DDS. Full progression unverified.",
        "engine_build_sha256": hashlib.sha256((ROOT / "android64/build/ilp32/court-build.json").read_bytes()).hexdigest(),
        "apk_sha256": hashlib.sha256(apk.read_bytes()).hexdigest(),
        "native_worker_sha256": hashlib.sha256(library.read_bytes()).hexdigest(),
        "tracked_patch_sha256": hashlib.sha256(run(["git", "diff"]).encode("utf-8")).hexdigest(),
        "app_sources_sha256": {
            str(path.relative_to(ROOT)): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted((ROOT / "android64/app").rglob("*")) if path.is_file()
        },
        "port_commit": run(["git", "rev-parse", "HEAD"]).strip(),
        "sse2neon_commit": run(["git", "-C", ROOT.parent / "sse2neon", "rev-parse", "HEAD"]).strip(),
    }
    (output / "apk-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Private build only:", apk)


if __name__ == "__main__":
    main()
