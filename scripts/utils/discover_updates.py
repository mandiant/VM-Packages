#!/usr/bin/env python
"""Discovers and lints candidate package updates without running installers."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

PKG_ID_RE = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*\.vm$")
SAFE_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
UPDATE_TYPES = ("GITHUB_URL", "MSIXBUNDLE_URL", "VERSION_URL", "DYNAMIC_URL", "DEPENDENCIES")


def restore_package_tree(package):
    pkg_rel = os.path.join("packages", package)
    subprocess.run(
        ["git", "checkout", "--", pkg_rel], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    subprocess.run(["git", "clean", "-fd", pkg_rel], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def build_deterministic_zip(source_dir, zip_path):
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for root, dirs, files in os.walk(source_dir):
            dirs.sort()
            files.sort()
            for fname in files:
                full_path = os.path.join(root, fname)
                rel_path = os.path.relpath(full_path, source_dir).replace(os.sep, "/")
                info = zipfile.ZipInfo(rel_path, date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                with open(full_path, "rb") as f:
                    zf.writestr(info, f.read())


def write_github_outputs(has_candidates, sha256_hex):
    github_output = os.environ.get("GITHUB_OUTPUT")
    lines = [
        f"has_candidates={'true' if has_candidates else 'false'}\n",
        f"candidates_sha256={sha256_hex}\n",
    ]
    if github_output:
        with open(github_output, "a", encoding="utf-8") as f:
            f.writelines(lines)
    for line in lines:
        print(line.strip())


def main():
    packages_root = "packages"
    staging_dir = "candidates"
    zip_path = "candidates.zip"

    if os.path.exists(staging_dir):
        shutil.rmtree(staging_dir)
    if os.path.exists(zip_path):
        os.remove(zip_path)
    os.makedirs(staging_dir, exist_ok=True)

    manifest = []
    packages = sorted(
        d for d in os.listdir(packages_root) if os.path.isdir(os.path.join(packages_root, d)) and PKG_ID_RE.fullmatch(d)
    )

    for package in packages:
        print(f"Checking {package}...")
        for update_type in UPDATE_TYPES:
            try:
                res = subprocess.run(
                    [
                        sys.executable,
                        os.path.join("scripts", "utils", "update_package.py"),
                        package,
                        "--update_type",
                        update_type,
                    ],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                version = res.stdout.strip()
                if res.returncode != 0 or not version or not SAFE_VERSION_RE.fullmatch(version):
                    continue

                lint_res = subprocess.run(
                    [sys.executable, os.path.join("scripts", "test", "lint.py"), os.path.join("packages", package)],
                    capture_output=True,
                    text=True,
                    check=False,
                )
                if lint_res.returncode != 0:
                    print(f"{package} {version} - linter FAILED ({update_type})", file=sys.stderr)
                    continue

                dest_dir = os.path.join(staging_dir, package, update_type)
                os.makedirs(dest_dir, exist_ok=True)
                nuspec_src = os.path.join("packages", package, f"{package}.nuspec")
                shutil.copyfile(nuspec_src, os.path.join(dest_dir, f"{package}.nuspec"))

                install_src = os.path.join("packages", package, "tools", "chocolateyinstall.ps1")
                if os.path.isfile(install_src):
                    os.makedirs(os.path.join(dest_dir, "tools"), exist_ok=True)
                    shutil.copyfile(install_src, os.path.join(dest_dir, "tools", "chocolateyinstall.ps1"))

                manifest.append(
                    {
                        "package": package,
                        "update_type": update_type,
                        "version": version,
                    }
                )
                print(f"Discovered candidate: {package} -> {version} ({update_type})")
            finally:
                restore_package_tree(package)

    if not manifest:
        shutil.rmtree(staging_dir, ignore_errors=True)
        write_github_outputs(False, "")
        return 0

    with open(os.path.join(staging_dir, "manifest.json"), "w", encoding="utf-8") as mf:
        json.dump(manifest, mf, indent=2, sort_keys=True)
        mf.write("\n")

    build_deterministic_zip(staging_dir, zip_path)
    shutil.rmtree(staging_dir, ignore_errors=True)

    digest = hashlib.sha256()
    with open(zip_path, "rb") as zf:
        for chunk in iter(lambda: zf.read(65536), b""):
            digest.update(chunk)

    write_github_outputs(True, digest.hexdigest())
    return 0


if __name__ == "__main__":
    sys.exit(main())
