#!/usr/bin/env python
"""Verifies candidate bundle SHA256 and commits only tested, schema-valid package updates."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile

PKG_ID_RE = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*\.vm$")
SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")
SAFE_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,63}$")
ALLOWED_UPDATE_TYPES = {"GITHUB_URL", "MSIXBUNDLE_URL", "VERSION_URL", "DYNAMIC_URL", "DEPENDENCIES"}


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_confined_file(packages_root_real, rel_target_parts, data_bytes):
    target_path = os.path.join(packages_root_real, *rel_target_parts)
    if os.path.islink(target_path):
        raise ValueError(f"Refusing symlink target: {target_path}")
    target_real = os.path.realpath(target_path)
    if not target_real.startswith(packages_root_real + os.sep):
        raise ValueError(f"Target escapes packages root: {target_path}")
    parent_dir = os.path.dirname(target_real)
    if os.path.islink(parent_dir):
        raise ValueError(f"Refusing symlink directory: {parent_dir}")
    os.makedirs(parent_dir, exist_ok=True)
    with open(target_real, "wb") as out_f:
        out_f.write(data_bytes)


def main():
    parser = argparse.ArgumentParser(allow_abbrev=False)
    parser.add_argument("--candidates_zip", default="artifacts/update-candidates/candidates.zip")
    parser.add_argument("--passed_json", default="artifacts/passed-updates/passed.json")
    parser.add_argument("--packages_dir", default="packages")
    args = parser.parse_args()

    expected_sha256 = os.environ.get("EXPECTED_SHA256", "").strip().lower()
    if not SHA256_RE.fullmatch(expected_sha256):
        print("Missing or invalid EXPECTED_SHA256 environment variable", file=sys.stderr)
        return 2

    if not os.path.isfile(args.candidates_zip):
        print(f"Candidates zip not found: {args.candidates_zip}", file=sys.stderr)
        return 2

    actual_sha256 = sha256_file(args.candidates_zip).lower()
    if actual_sha256 != expected_sha256:
        print(
            f"SHA256 mismatch on {args.candidates_zip}: expected {expected_sha256}, got {actual_sha256}",
            file=sys.stderr,
        )
        return 2

    if not os.path.isfile(args.passed_json):
        print("No passed.json found; nothing to commit.")
        return 0

    with open(args.passed_json, "r", encoding="utf-8-sig") as pf:
        raw_passed = pf.read().strip()
        passed_list = json.loads(raw_passed) if raw_passed else []

    if isinstance(passed_list, dict):
        passed_list = [passed_list]
    if not isinstance(passed_list, list):
        print("passed.json must contain a JSON list", file=sys.stderr)
        return 2

    if not passed_list:
        print("Zero candidate updates passed install testing.")
        return 0

    packages_root_real = os.path.realpath(args.packages_dir)

    with zipfile.ZipFile(args.candidates_zip, "r") as zf:
        manifest_entries = json.loads(zf.read("manifest.json").decode("utf-8"))
        manifest_map = {}
        for item in manifest_entries:
            pkg = item.get("package", "")
            utype = item.get("update_type", "")
            ver = item.get("version", "")
            if PKG_ID_RE.fullmatch(pkg) and utype in ALLOWED_UPDATE_TYPES and SAFE_VERSION_RE.fullmatch(ver):
                manifest_map[(pkg, utype)] = ver

        seen_packages = set()
        validated_winners = []
        for entry in passed_list:
            if not isinstance(entry, dict):
                print("Invalid entry in passed.json", file=sys.stderr)
                return 2
            pkg = entry.get("package", "")
            utype = entry.get("update_type", "")
            if not PKG_ID_RE.fullmatch(pkg) or utype not in ALLOWED_UPDATE_TYPES:
                print(f"Invalid package/update_type in passed.json: {entry!r}", file=sys.stderr)
                return 2
            if pkg in seen_packages:
                print(f"Duplicate package entry in passed.json: {pkg}", file=sys.stderr)
                return 2
            if (pkg, utype) not in manifest_map:
                print(f"Untrusted (package, update_type) not in manifest: {(pkg, utype)!r}", file=sys.stderr)
                return 2
            pkg_dir = os.path.join(packages_root_real, pkg)
            if not os.path.isdir(pkg_dir) or os.path.islink(pkg_dir):
                print(f"Unknown local package directory: {pkg}", file=sys.stderr)
                return 2
            seen_packages.add(pkg)
            validated_winners.append((pkg, utype, manifest_map[(pkg, utype)]))

        subprocess.run(["git", "config", "user.email", "vm-packages@google.com"], check=True)
        subprocess.run(["git", "config", "user.name", "vm-packages"], check=True)

        zip_names = set(zf.namelist())
        for pkg, utype, version in validated_winners:
            nuspec_arc = f"{pkg}/{utype}/{pkg}.nuspec"
            if nuspec_arc not in zip_names:
                print(f"Missing {nuspec_arc} in candidates.zip", file=sys.stderr)
                return 2
            write_confined_file(packages_root_real, [pkg, f"{pkg}.nuspec"], zf.read(nuspec_arc))

            install_arc = f"{pkg}/{utype}/tools/chocolateyinstall.ps1"
            if install_arc in zip_names:
                write_confined_file(packages_root_real, [pkg, "tools", "chocolateyinstall.ps1"], zf.read(install_arc))

            pkg_rel = f"packages/{pkg}/"
            subprocess.run(["git", "add", "--", pkg_rel], check=True)
            commit_msg = f"Fix broken hash in {pkg}" if utype == "DYNAMIC_URL" else f"Update {pkg} to {version}"
            subprocess.run(["git", "commit", "-m", commit_msg], check=True)
            print(f"{pkg} {version} - COMMITTED ({utype})")

    return 0


if __name__ == "__main__":
    sys.exit(main())
