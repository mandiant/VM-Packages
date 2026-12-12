#!/usr/bin/env python
import argparse
import json
import sys

import create_package_template

IGNORED_KEYS = {"why", "dependencies", "info"}
ALLOWED_KEYS = {
    "type",
    "pkg_name",
    "version",
    "authors",
    "description",
    "tool_name",
    "category",
    "target_url",
    "target_hash",
    "target_file",
    "shim_path",
    "dependency",
    "console_app",
    "inner_folder",
    "arguments",
}


def main():
    parser = argparse.ArgumentParser(
        description=(
            "Wrapper for 'create_package_template.py' that receives the arguments from JSON data "
            "and prints the package name."
        ),
        allow_abbrev=False,
    )
    parser.add_argument("--json_str", type=str, help="JSON string")
    parser.add_argument("--json_file", type=str, help="JSON file path")
    args = parser.parse_args()

    if args.json_str:
        pkg = json.loads(args.json_str)
    elif args.json_file:
        with open(args.json_file, "r", encoding="utf-8") as f:
            pkg = json.load(f)
    else:
        raise parser.error("missing --json_str or --json_file argument")

    if not isinstance(pkg, dict):
        print("JSON payload must be an object", file=sys.stderr)
        sys.exit(2)

    pkg_name = pkg.get("pkg_name")
    if not isinstance(pkg_name, str) or not pkg_name.strip():
        print("Missing or invalid 'pkg_name' in JSON payload", file=sys.stderr)
        sys.exit(2)

    cmd_args = ["--disallow_existing"]
    for k, v in pkg.items():
        if k in IGNORED_KEYS:
            continue
        if k not in ALLOWED_KEYS:
            print(f"Ignoring unexpected JSON field: {k}", file=sys.stderr)
            continue
        if v is None:
            v = ""
        if not isinstance(v, str):
            print(f"Field '{k}' must be a string", file=sys.stderr)
            sys.exit(2)
        # Use "--argument=<value>" format to avoid issues if the value starts with "-"
        cmd_args.append(f"--{k}={v}")

    rc = create_package_template.main(cmd_args)
    if rc != 0:
        sys.exit(rc if isinstance(rc, int) and rc > 0 else 1)

    # Print normalized package name so workflows/new_package.yml can use it safely
    print(pkg_name.strip().lower())


if __name__ == "__main__":
    main()
