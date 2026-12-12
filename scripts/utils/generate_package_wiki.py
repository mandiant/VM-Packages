import argparse
import json
import os
import pathlib
import re
import xml.etree.ElementTree as ET
from collections import defaultdict
from urllib.parse import urlparse
from urllib.request import urlopen

DEFAULT_CONFIG_URL = "https://raw.githubusercontent.com/mandiant/flare-vm/main/config.xml"
PACKAGE_URL_BASE = "https://github.com/mandiant/VM-Packages/tree/main/packages"
PKG_ID_RE = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*\.vm$")


def sanitize_table_cell(text):
    if not text:
        return ""
    return re.sub(r"[\r\n]+", " ", text).replace("|", "\\|").strip()


def is_safe_web_url(url):
    if not url or any(c in url for c in (" ", "\t", "\r", "\n", ")", "(", '"', "'")):
        return False
    parsed = urlparse(url)
    return parsed.scheme in ("https", "http") and bool(parsed.netloc)


def create_package_wiki_file(file_path, packages_by_category, default_packages):
    """Writes package information sorted by category to a Markdown wiki file."""
    wiki_content = f"""This page documents the available VM packages sorted by category.
The packages in the [FLARE-VM default configuration]({DEFAULT_CONFIG_URL}) are marked in bold.
Note that packages installed as dependencies may not be marked in bold and still installed as part of the default configuration.

> **Note:**
> This page is [generated automatically](https://github.com/mandiant/VM-Packages/blob/main/.github/workflows/generate_package_wiki.yml).
> Do not edit it manually.\n
"""
    for category, packages in sorted(packages_by_category.items()):
        safe_category = sanitize_table_cell(category)
        wiki_content += f"## {safe_category}\n\n"
        wiki_content += "| Package | Description |\n"
        wiki_content += "| ------- | ----------- |\n"

        for pkg_name, description, project_url in sorted(packages):
            if not PKG_ID_RE.fullmatch(pkg_name):
                continue
            package_url = f"{PACKAGE_URL_BASE}/{pkg_name}"
            display_name = f"**{pkg_name}**" if pkg_name in default_packages else pkg_name
            safe_desc = sanitize_table_cell(description)

            # Append a link to the project's URL to the description if valid
            if is_safe_web_url(project_url):
                safe_desc = f"{safe_desc} [Link]({project_url})"

            wiki_content += f"| [{display_name}]({package_url}) | {safe_desc} |\n"

        wiki_content += "\n\n"
    os.makedirs(os.path.dirname(os.path.abspath(file_path)), exist_ok=True)
    with open(file_path, "w", encoding="utf-8") as f:
        f.write(wiki_content)


def write_packages_badge(packages_dir, badge_path):
    """Writes Shields.io endpoint JSON badge with total package directory count."""
    num_packages = sum(1 for p in pathlib.Path(packages_dir).iterdir() if p.is_dir())
    os.makedirs(os.path.dirname(os.path.abspath(badge_path)), exist_ok=True)
    badge_payload = {
        "schemaVersion": 1,
        "label": "packages",
        "message": str(num_packages),
        "color": "blue",
    }
    with open(badge_path, "w", encoding="utf-8") as bf:
        json.dump(badge_payload, bf, indent=2)
        bf.write("\n")


def find_element_text(parent, tag_name):
    """Retrieves the text content of a specified XML element."""
    tag = parent.find(f"{{*}}{tag_name}")
    if tag is None:
        return None
    return tag.text


def get_default_packages():
    """Fetches and parses the packages in the default config."""
    with urlopen(DEFAULT_CONFIG_URL, timeout=30) as f:
        config_tree = ET.parse(f)

    packages_element = config_tree.getroot().find("packages")
    package_elements = packages_element.findall("package")
    return {pkg.get("name") for pkg in package_elements}


def get_packages_by_category(packages_dir):
    """Parses package metadata from .nuspec files and groups it by category."""
    if not pathlib.Path(packages_dir).is_dir():
        raise FileNotFoundError(f"Packages directory not found: {packages_dir}")

    packages_by_category = defaultdict(set)

    for nuspec_path in pathlib.Path(packages_dir).glob("**/*.nuspec"):
        nuspec_tree = ET.parse(nuspec_path)
        nuspec_metadata = nuspec_tree.find("{*}metadata")
        if nuspec_metadata is not None:
            category = find_element_text(nuspec_metadata, "tags")

            # Skip helper packages without a category (such as common.vm)
            if not category:
                continue

            package = find_element_text(nuspec_metadata, "id")
            description = find_element_text(nuspec_metadata, "description")
            project_url = find_element_text(nuspec_metadata, "projectUrl")

            packages_by_category[category].add((package, description, project_url))
    return packages_by_category


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create wiki of packages.", allow_abbrev=False)
    parser.add_argument("--packages", type=str, required=False, default="packages", help="Path to packages")
    parser.add_argument("--wiki", type=str, required=False, default="wiki/Packages.md", help="Path to the wiki")
    parser.add_argument(
        "--badge",
        type=str,
        required=False,
        default="wiki/badges/packages.json",
        help="Path to the Shields.io packages count JSON badge (empty string to skip)",
    )
    args = parser.parse_args()

    default_packages = get_default_packages()
    packages_by_category = get_packages_by_category(args.packages)
    create_package_wiki_file(args.wiki, packages_by_category, default_packages)
    if args.badge:
        write_packages_badge(args.packages, args.badge)
