import json
import os
import re
import sys
from datetime import datetime

PKG_ID_RE = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*\.vm$")
ALLOWED_OS_ALIASES = {"Win10": "windows-2022_daily.json", "Win11": "windows-2025_daily.json"}


def is_non_negative_int(value):
    return type(value) is int and value >= 0


def badge_color_for_failures(failure_count):
    if failure_count == 0:
        return "brightgreen"
    if failure_count == 1:
        return "orange"
    return "red"


def write_daily_badges(os_results, badges_dir="wiki/badges"):
    os.makedirs(badges_dir, exist_ok=True)
    for os_alias, badge_filename in ALLOWED_OS_ALIASES.items():
        if os_alias not in os_results:
            continue
        stats = os_results[os_alias]
        failures = stats["failure"]
        total = stats["success"] + failures
        message = f"{failures}/{total}"
        if failures == 0:
            message += " 🎉"
        payload = {
            "schemaVersion": 1,
            "label": f"failures {os_alias}",
            "message": message,
            "color": badge_color_for_failures(failures),
        }
        with open(os.path.join(badges_dir, badge_filename), "w", encoding="utf-8") as bf:
            json.dump(payload, bf, indent=2, ensure_ascii=False)
            bf.write("\n")


def main():
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
    artifacts_dir = os.path.join(repo_root, "downloaded_artifacts")  # GitHub downloads to a folder
    result_file = "success_failure.json"  # The final combined file
    log_file = "wiki/Daily-Failures.md"

    if not os.path.exists(artifacts_dir):
        print(f"Error: artifacts directory not found at {artifacts_dir}", file=sys.stderr)
        sys.exit(1)

    # Group results by allowlisted OS alias (Win10, Win11)
    os_results = {}

    for dirpath, _, filenames in os.walk(artifacts_dir):
        folder_name = os.path.basename(dirpath)
        if not folder_name.startswith("success_failure_"):
            continue

        parts = folder_name.split("_")
        if len(parts) < 3 or parts[2] not in ALLOWED_OS_ALIASES:
            print(f"Warn: Skipping unexpected artifact folder {folder_name!r}", file=sys.stderr)
            continue
        os_alias = parts[2]

        if os_alias not in os_results:
            os_results[os_alias] = {"success": 0, "failure": 0, "failures": []}

        for filename in filenames:
            if filename == "success_failure.json":
                filepath = os.path.join(dirpath, filename)
                try:
                    with open(filepath, encoding="utf-8-sig") as f:
                        data = json.load(f)
                    if not isinstance(data, dict):
                        raise ValueError("JSON root must be an object")
                    succ = data.get("success", 0)
                    fail = data.get("failure", 0)
                    raw_failures = data.get("failures", [])
                    if not is_non_negative_int(succ) or not is_non_negative_int(fail):
                        raise ValueError("success/failure counters must be non-negative integers")
                    if not isinstance(raw_failures, list):
                        raise ValueError("failures field must be a list")
                    valid_failures = [pkg for pkg in raw_failures if isinstance(pkg, str) and PKG_ID_RE.fullmatch(pkg)]
                    os_results[os_alias]["success"] += succ
                    os_results[os_alias]["failure"] += fail
                    os_results[os_alias]["failures"].extend(valid_failures)
                except Exception as e:
                    print(f"Warn: Failed to read {filename} in {dirpath}: {e}", file=sys.stderr)

    if not os_results:
        print("No results found to combine!")
        sys.exit(0)

    total_success = sum(r["success"] for r in os_results.values())
    total_failed = sum(r["failure"] for r in os_results.values())
    total_packages = total_success + total_failed
    all_failures = []
    for r in os_results.values():
        all_failures.extend(r["failures"])

    final_result = {
        "success": total_success,
        "failure": total_failed,
        "total": total_packages,
        "failures": all_failures,
    }
    with open(result_file, "w", encoding="utf-8") as f:
        json.dump(final_result, f, indent=4)

    for os_alias, stats in os_results.items():
        os_result = {
            "success": stats["success"],
            "failure": stats["failure"],
            "total": stats["success"] + stats["failure"],
            "failures": stats["failures"],
        }
        with open(f"success_failure_{os_alias}.json", "w", encoding="utf-8") as f:
            json.dump(os_result, f, indent=4)

    write_daily_badges(os_results)

    repo = os.environ.get("GITHUB_REPOSITORY", "mandiant/VM-Packages")
    url = f"https://github.com/{repo}"
    run_number = os.environ.get("GITHUB_RUN_NUMBER", "0")
    run_id = os.environ.get("GITHUB_RUN_ID", "0")
    commit = os.environ.get("GITHUB_SHA", "main")
    date = datetime.today().strftime("%Y-%m-%d %H:%M")

    new_lines = []
    for os_alias in sorted(os_results):
        stats = os_results[os_alias]
        total_os = stats["success"] + stats["failure"]
        run_link = f"[#{run_number}]({url}/actions/runs/{run_id}) {os_alias}"
        log_line = f"| {run_link} | {date} | {stats['failure']}/{total_os} |"
        if stats["failures"]:
            unique_failures = sorted(set(stats["failures"]))
            for package in unique_failures:
                log_line += f" [{package}]({url}/blob/{commit}/packages/{package})"
        else:
            log_line += " :partying_face: "
        log_line += " |\n"
        new_lines.append(log_line)

    # Insert into wiki file (matches live 3-line wiki header)
    header_size = 3
    max_entries = 200

    os.makedirs(os.path.dirname(log_file), exist_ok=True)
    if not os.path.exists(log_file):
        with open(log_file, "w", encoding="utf-8") as f:
            f.write("# Daily Failures\n| Run | Date | Count | Packages |\n| :---- | :---- | :---- | :------- |\n")

    with open(log_file, encoding="utf-8") as f:
        lines = f.readlines()

    with open(log_file, "w", encoding="utf-8") as f:
        f.writelines(lines[:header_size] + new_lines + lines[header_size:max_entries])


if __name__ == "__main__":
    main()
