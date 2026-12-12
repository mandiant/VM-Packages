import glob
import json
import os
import re
import shutil
import subprocess

log_file = "wiki/MyGet-Version-Mismatches.md"
badge_file = "wiki/badges/myget_mismatches.json"
source = "https://www.myget.org/F/vm-packages/api/v2"
PKG_ID_RE = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*\.vm$")
SAFE_VERSION_RE = re.compile(r"^[A-Za-z0-9._+-]+$")


# Convert 1.02.0 to 1.2 to ensure we compare versions consistently
def format_version(version):
    version = re.sub(r"\.0(?P<digit>\d)", lambda x: f".{x.group('digit')}", version)
    return re.sub(r"(\.0+)+$", "", version)


def get_remote_version(package_name):
    if not PKG_ID_RE.fullmatch(package_name):
        return ""
    choco_bin = shutil.which("choco.exe") or shutil.which("choco") or "choco"
    try:
        res = subprocess.run(
            [choco_bin, "find", "-er", package_name, "-s", source],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return ""
    m = re.search(rf"^{re.escape(package_name)}\|(?P<version>.+)", res.stdout, re.M)
    if not m:
        return ""
    ver = m.group("version").strip()
    if not SAFE_VERSION_RE.fullmatch(ver):
        return ""
    return ver


def main():
    mismatches = []
    nuspecs_path = "packages/*/*.nuspec"
    nuspecs = sorted(glob.glob(nuspecs_path))
    for nuspec in nuspecs:
        with open(nuspec, "r", encoding="utf-8") as file:
            nuspec_content = file.read()

        # Find local package version
        m = re.search("<id>(?P<name>[^<]+)</id>", nuspec_content)
        m2 = re.search("<version>(?P<version>[^<]+)</version>", nuspec_content)

        if m and m2:
            name = m.group("name").strip()
            local_version = m2.group("version").strip()
            if not PKG_ID_RE.fullmatch(name) or not SAFE_VERSION_RE.fullmatch(local_version):
                continue
            my_get_version = get_remote_version(name)
            if format_version(local_version) != format_version(my_get_version):
                mismatches.append([name, my_get_version, local_version])

    os.makedirs(os.path.dirname(log_file), exist_ok=True)
    with open(log_file, "w", encoding="utf-8") as log_f:
        if not mismatches:
            log_f.write("**All local versions match MyGet versions** :tada:")
        else:
            w1 = 40
            w2 = 25
            log_f.write("The following packages local version do not match the latest version in MyGet.\n\n")
            log_f.write(
                f"| {'Package Name'.ljust(w1)} | {'MyGet version'.ljust(w2)} | {'Local version'.ljust(w2)} |\n"
                "|-|-|-|\n"
            )
            for mismatch in mismatches:
                log_f.write(f"| {mismatch[0].ljust(w1)} | {mismatch[1].rjust(w2)} | {mismatch[2].rjust(w2)} |\n")

    count = len(mismatches)
    os.makedirs(os.path.dirname(badge_file), exist_ok=True)
    badge_payload = {
        "schemaVersion": 1,
        "label": "MyGet mismatches",
        "message": str(count),
        "color": "brightgreen" if count == 0 else "red",
    }
    with open(badge_file, "w", encoding="utf-8") as bf:
        json.dump(badge_payload, bf, indent=2)
        bf.write("\n")

    print(count)


if __name__ == "__main__":
    main()
