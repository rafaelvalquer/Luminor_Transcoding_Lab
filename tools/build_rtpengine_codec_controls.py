"""Build like-for-like bcg729 controls inside the Debian RTPengine lab image."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess

from prepare import make_fixed_wrap


ROOT = Path(__file__).resolve().parents[1]
VERSION = "1.1.1-3+deb13u1"
SOURCE_FILES = {
    f"bcg729_{VERSION}.dsc": "31301d587807f39fe9f8bf175f6d37c6c5092ecba55232d14cecb74ddc2d688c",
    f"bcg729_{VERSION}.debian.tar.xz": "4674343d5150b5b60db633c1a8ee54590f0a1714928f77e74ee641e004dd14b6",
    "bcg729_1.1.1.orig.tar.gz": "68599a850535d1b182932b3f86558ac8a76d4b899a548183b062956c5fdc916d",
}


def capture(*command, cwd=None, env=None):
    return subprocess.check_output(command, cwd=cwd, env=env, text=True).strip()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def abi(path):
    symbols = capture("nm", "-D", "--defined-only", "--format=posix", str(path)).splitlines()
    dynamic = capture("readelf", "-d", str(path)).splitlines()
    soname = next(line.partition("[")[2].rstrip("]") for line in dynamic if "(SONAME)" in line)
    return {"soname": soname, "symbols": sorted(line.split()[0] for line in symbols)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("debian_source_dir", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    source_dir = args.debian_source_dir.resolve(strict=True)
    for name, expected in SOURCE_FILES.items():
        if digest(source_dir / name) != expected:
            parser.error(f"Source hash differs for {name}")
    version = capture("dpkg-query", "-W", "-f=${Version}", "libbcg729-0")
    if version != VERSION:
        parser.error(f"Expected libbcg729-0 {VERSION}, got {version}")
    package_paths = capture("dpkg-query", "-L", "libbcg729-0").splitlines()
    packaged, = (Path(path) for path in package_paths if path.endswith("/libbcg729.so.0"))

    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    base = output / "debian-source"
    subprocess.run(("dpkg-source", "-x", str(source_dir / f"bcg729_{VERSION}.dsc"), str(base)), check=True)
    fixed = output / "debian-exact-source"
    make_fixed_wrap(base, fixed)
    env = dict(os.environ, DEB_BUILD_MAINT_OPTIONS="hardening=+all")
    flags = {key: capture("dpkg-buildflags", "--get", key, cwd=base, env=env)
             for key in ("CPPFLAGS", "CFLAGS", "LDFLAGS")}
    reference_abi = abi(packaged)
    arms = {"A": {"library": str(packaged), "sha256": digest(packaged)}}
    for arm, tree in (("B", base), ("C", base), ("D", fixed)):
        directory = output / arm
        lto = "" if arm == "B" else " -flto"
        defines = f" -I{ROOT / 'native'} -DLUM_POSTFILTER_RESIDUAL_AVX2=1" if arm == "D" else ""
        configure = (
            "cmake", "-S", str(tree), "-B", str(directory), "-G", "Ninja",
            "-DCMAKE_BUILD_TYPE=None", "-DCMAKE_EXPORT_COMPILE_COMMANDS=ON", "-DCMAKE_C_COMPILER=gcc",
            "-DBUILD_SHARED_LIBS=YES", "-DENABLE_UNIT_TESTS=NO", "-DENABLE_STATIC=OFF", "-DENABLE_SHARED=ON",
            f"-DCMAKE_C_FLAGS={flags['CPPFLAGS']} {flags['CFLAGS']}{lto}{defines}",
            f"-DCMAKE_SHARED_LINKER_FLAGS={flags['LDFLAGS']}{lto}",
        )
        with (output / f"{arm}.log").open("w", encoding="utf-8") as log:
            subprocess.run(configure, check=True, stdout=log, stderr=subprocess.STDOUT)
            subprocess.run(("cmake", "--build", str(directory), "--parallel", str(args.jobs), "--target", "bcg729"),
                           check=True, stdout=log, stderr=subprocess.STDOUT)
        library, = directory.rglob("libbcg729.so.0")
        if abi(library) != reference_abi:
            raise RuntimeError(f"Loaded ABI would differ for {arm}")
        arms[arm] = {"library": str(library), "sha256": digest(library), "configure": configure}

    manifest = {"debian_version": version, "sources": SOURCE_FILES, "flags": flags,
                "compiler": capture("gcc", "--version").splitlines()[0], "abi": reference_abi, "arms": arms}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
