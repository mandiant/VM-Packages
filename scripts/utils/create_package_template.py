import argparse
import datetime
import logging
import os
import re
import sys
import textwrap
import time
from urllib.parse import urlparse
from xml.sax.saxutils import escape as xml_escape

# Set up logger
logging.basicConfig(
    format="%(asctime)s %(levelname)-8s [%(filename)s:%(lineno)d] %(message)s",
    level=logging.INFO,
    datefmt="%H:%M:%S",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)

root_path = os.path.abspath(os.path.join(__file__, "../../.."))
with open(f"{root_path}/categories.txt", encoding="utf-8") as file:
    CATEGORIES = [line.rstrip() for line in file]

PKG_NAME_RE = re.compile(r"^[a-z0-9]+(?:[._-][a-z0-9]+)*$")
VERSION_RE = re.compile(r"^\d+(?:\.\d+){0,3}$")
SHA256_RE = re.compile(r"^[a-fA-F0-9]{64}$")
NODE_TOOL_RE = re.compile(r"^(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*$")
PIP_TOOL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]*[A-Za-z0-9])?$")
IDA_TOOL_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*$")
CONTROL_CHARS_RE = re.compile(r"[\x00-\x1f\x7f]")
WINDOWS_FORBIDDEN_CHARS = set('<>:"|?*')
RESERVED_PACKAGE_NAMES = {"update"}
RESERVED_BINARY_STEMS = {
    "7z",
    "choco",
    "cmd",
    "explorer",
    "git",
    "mshta",
    "node",
    "npm",
    "powershell",
    "pwsh",
    "py",
    "python",
    "regsvr32",
    "rundll32",
    "shimgen",
}


def ps_quote_escape(value):
    return value.replace("'", "''")


def xml_field_escape(value):
    return xml_escape(value, {'"': "&quot;", "'": "&apos;"})


def reject_control_chars(value, field_name):
    if CONTROL_CHARS_RE.search(value):
        raise ValueError(f"'{field_name}' must not contain control characters or newlines")


def validate_relative_win_path(value, field_name):
    reject_control_chars(value, field_name)
    if ":" in value or value.startswith(("/", "\\")):
        raise ValueError(f"'{field_name}' must be a relative path")
    parts = [p for p in re.split(r"[\\/]+", value) if p]
    if not parts or any(p in (".", "..") for p in parts):
        raise ValueError(f"'{field_name}' contains invalid path segments")
    if any(c in WINDOWS_FORBIDDEN_CHARS for c in value):
        raise ValueError(f"'{field_name}' contains invalid Windows filename characters")


def validate_template_inputs(pkg_type, kwargs):
    for key, val in kwargs.items():
        if isinstance(val, str):
            reject_control_chars(val, key)

    pkg_name = kwargs.get("pkg_name", "")
    if not PKG_NAME_RE.fullmatch(pkg_name) or pkg_name in RESERVED_PACKAGE_NAMES:
        raise ValueError(f"Invalid pkg_name: {pkg_name!r}")

    version = kwargs.get("version", "")
    if not VERSION_RE.fullmatch(version):
        raise ValueError(f"Invalid version: {version!r}")
    segments = version.split(".")
    if len(segments) == 4:
        try:
            datetime.datetime.strptime(segments[3], "%Y%m%d")
        except ValueError as exc:
            raise ValueError(f"Fourth version segment must be YYYYMMDD: {version!r}") from exc

    authors = kwargs.get("authors", "").strip()
    if not authors:
        raise ValueError("'authors' must not be empty")

    description = kwargs.get("description", "").strip()
    if not description or len(description) > 175:
        raise ValueError("'description' must be between 1 and 175 characters")

    category = kwargs.get("category", "")
    if category not in CATEGORIES:
        raise ValueError(f"Invalid category: {category!r}")

    tool_name = kwargs.get("tool_name", "")
    if not tool_name:
        raise ValueError("'tool_name' must not be empty")
    tool_stem = os.path.splitext(os.path.basename(tool_name))[0].lower()
    if tool_stem in RESERVED_BINARY_STEMS:
        raise ValueError(f"Reserved tool_name is not allowed: {tool_name!r}")

    if pkg_type == "NODE":
        if not NODE_TOOL_RE.fullmatch(tool_name):
            raise ValueError(f"Invalid npm package tool_name: {tool_name!r}")
    elif pkg_type == "PIP":
        if not PIP_TOOL_RE.fullmatch(tool_name):
            raise ValueError(f"Invalid pip package tool_name: {tool_name!r}")
    elif pkg_type == "IDA_PLUGIN":
        if not IDA_TOOL_RE.fullmatch(tool_name) or ".." in tool_name:
            raise ValueError(f"Invalid IDA plugin tool_name: {tool_name!r}")
    else:
        if any(sep in tool_name for sep in ("/", "\\")) or ".." in tool_name:
            raise ValueError(f"'tool_name' must not contain path separators or '..': {tool_name!r}")
        if any(c in WINDOWS_FORBIDDEN_CHARS for c in tool_name):
            raise ValueError(f"'tool_name' contains invalid filename characters: {tool_name!r}")

    required_args = set(TYPES[pkg_type]["arguments"])

    target_url = kwargs.get("target_url", "")
    if "target_url" in required_args or target_url:
        if any(c in target_url for c in (" ", "\t", "'", '"', "`")):
            raise ValueError("'target_url' contains forbidden quote or whitespace characters")
        parsed = urlparse(target_url)
        if parsed.scheme != "https" or not parsed.netloc:
            raise ValueError("'target_url' must be a valid https:// URL")

    target_hash = kwargs.get("target_hash", "")
    if "target_hash" in required_args or target_hash:
        if not SHA256_RE.fullmatch(target_hash):
            raise ValueError("'target_hash' must be a 64-character hexadecimal SHA256 digest")

    target_file = kwargs.get("target_file", "")
    if "target_file" in required_args or target_file:
        validate_relative_win_path(target_file, "target_file")

    shim_path = kwargs.get("shim_path", "")
    if "shim_path" in required_args or shim_path:
        validate_relative_win_path(shim_path, "shim_path")

    dependency = kwargs.get("dependency", "")
    if "dependency" in required_args or dependency:
        if not PKG_NAME_RE.fullmatch(dependency):
            raise ValueError(f"Invalid dependency ID: {dependency!r}")

    for bool_field in ("console_app", "inner_folder"):
        val = kwargs.get(bool_field, "")
        if val and val not in ("false", "true"):
            raise ValueError(f"'{bool_field}' must be 'false' or 'true'")


# If the dependency/tool's version uses the 4th segment, update the package's
# version to use the current date (YYYYMMDD) in the 4th segment
def package_version(dependency_version):
    version_segments = dependency_version.split(".")
    if len(version_segments) < 4:
        return dependency_version
    version_segments[3] = time.strftime("%Y%m%d")
    return ".".join(version_segments[:4])


UNINSTALL_TEMPLATE_NAME = "chocolateyuninstall.ps1"
INSTALL_TEMPLATE_NAME = "chocolateyinstall.ps1"

"""
Needs the following format strings:
    pkg_name="...", version="...", authors="...", description="..."
"""
NUSPEC_TEMPLATE_NAME = "{}.vm.nuspec"
NUSPEC_TEMPLATE = r"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://schemas.microsoft.com/packaging/2015/06/nuspec.xsd">
  <metadata>
    <id>{pkg_name}.vm</id>
    <version>{version}</version>
    <authors>{authors}</authors>
    <description>{description}</description>
    <dependencies>
      <dependency id="common.vm" version="0.0.0.20250206" />
    </dependencies>
    <tags>{category}</tags>
  </metadata>
</package>
"""

NUSPEC_TEMPLATE_NODE = r"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://schemas.microsoft.com/packaging/2015/06/nuspec.xsd">
  <metadata>
    <id>{pkg_name}.vm</id>
    <version>{version}</version>
    <authors>{authors}</authors>
    <description>{description}</description>
    <dependencies>
      <dependency id="common.vm" version="0.0.0.20250206" />
      <dependency id="nodejs.vm" version="0.0.0.20260820" />
    </dependencies>
    <tags>{category}</tags>
  </metadata>
</package>
"""

NUSPEC_TEMPLATE_PIP = r"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://schemas.microsoft.com/packaging/2015/06/nuspec.xsd">
  <metadata>
    <id>{pkg_name}.vm</id>
    <version>{version}</version>
    <authors>{authors}</authors>
    <description>{description}</description>
    <dependencies>
      <dependency id="common.vm" version="0.0.0.20250206" />
      <dependency id="python3.vm" />
    </dependencies>
    <tags>{category}</tags>
  </metadata>
</package>
"""

"""
Needs the following format strings:
    pkg_name="...", version="...", authors="...", description="...", dependency="...", dependency_version="..."
"""
NUSPEC_TEMPLATE_METAPACKAGE = r"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://schemas.microsoft.com/packaging/2015/06/nuspec.xsd">
  <metadata>
    <id>{pkg_name}.vm</id>
    <version>{version}</version>
    <authors>{authors}</authors>
    <description>{description}</description>
    <dependencies>
      <dependency id="common.vm" version="0.0.0.20250206" />
      <dependency id="{dependency}" version="[{dependency_version}]" />
    </dependencies>
    <tags>{category}</tags>
  </metadata>
</package>
"""

ZIP_EXE_TEMPLATE = r"""$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = '{tool_name}'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

$zipUrl = '{target_url}'
$zipSha256 = '{target_hash}'
$arguments = '{arguments}'

VM-Install-From-Zip $toolName $category $zipUrl -zipSha256 $zipSha256 -consoleApp ${console_app} -innerFolder ${inner_folder} -arguments $arguments
"""

INSTALLER_EXE_TEMPLATE = r"""$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = '{tool_name}'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

$exeUrl = '{target_url}'
$exeSha256 = '{target_hash}'

$toolDir = Join-Path ${{Env:RAW_TOOLS_DIR}} $toolName
$executablePath = (Join-Path $toolDir '{target_file}')
VM-Install-With-Installer $toolName $category "EXE" "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /Dir=`"$($toolDir)`"" `
    $executablePath $exeUrl -sha256 $exeSha256
"""

"""
Needs the following format strings:
    tool_name="...", category="..."
"""
NODE_TEMPLATE = r"""$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = '{tool_name}'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)
$arguments = '{arguments}'

VM-Install-Node-Tool -toolName $toolName -category $category -arguments $arguments
"""

"""
Needs the following format strings:
    tool_name="...", category="...", shim_path="..."
"""
METAPACKAGE_TEMPLATE = r"""$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

try {{
  $toolName = '{tool_name}'
  $category = VM-Get-Category($MyInvocation.MyCommand.Definition)
  $shimPath = '{shim_path}'

  $executablePath = Join-Path ${{Env:ChocolateyInstall}} $shimPath -Resolve
  VM-Install-Shortcut -toolName $toolName -category $category -executablePath $executablePath -runAsAdmin
}} catch {{
  VM-Write-Log-Exception $_
}}
"""

"""
Needs the following format strings:
    tool_name="...", category="...", target_url="...", target_hash="...", console_app="..."
"""
SINGLE_EXE_TEMPLATE = r"""$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = '{tool_name}'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

$exeUrl = '{target_url}'
$exeSha256 = '{target_hash}'
$arguments = '{arguments}'

VM-Install-Single-Exe $toolName $category $exeUrl -exeSha256 $exeSha256 -consoleApp ${console_app} -arguments $arguments
"""

"""
Needs the following format strings:
    tool_name="...", category="...", target_url="...", target_hash="..."
"""
SINGLE_PS1_TEMPLATE = r"""$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = '{tool_name}'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

$ps1Url = '{target_url}'
$ps1Sha256 = '{target_hash}'

VM-Install-Single-Ps1 $toolName $category $ps1Url -ps1Sha256 $ps1Sha256
"""

"""
Needs the following format strings:
    tool_name="...", target_url="...", target_hash="..."
"""
IDA_PLUGIN_TEMPLATE = r"""$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$pluginName = '{tool_name}'
$pluginUrl = '{target_url}'
$pluginSha256 = '{target_hash}'

VM-Install-IDA-Plugin -pluginName $pluginName -pluginUrl $pluginUrl -pluginSha256 $pluginSha256
"""

"""
Needs the following format strings:
    tool_name="...", category="..."
"""

PIP_TEMPLATE = r"""$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = '{tool_name}'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)
$version = '=={version}'
$arguments = '{arguments}'

VM-Install-With-Pip -toolName $toolName -category $category -version $version -arguments $arguments
"""

"""
Needs the following format strings:
    tool_name="...", category="..."
"""

GENERIC_UNINSTALL_TEMPLATE = r"""$ErrorActionPreference = 'Continue'
Import-Module vm.common -Force -DisableNameChecking

$toolName = '{tool_name}'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

VM-Uninstall $toolName $category
"""

UNINSTALLER_EXE_TEMPLATE = r"""$ErrorActionPreference = 'Continue'
Import-Module vm.common -Force -DisableNameChecking

$toolName = '{tool_name}'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

VM-Uninstall-With-Uninstaller $toolName $category "EXE" "/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-"

VM-Uninstall $toolName $category
"""

"""
Needs the following format strings:
    tool_name="...", category="..."
"""
METAPACKAGE_UNINSTALL_TEMPLATE = r"""$ErrorActionPreference = 'Continue'
Import-Module vm.common -Force -DisableNameChecking

$toolName = '{tool_name}'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

VM-Remove-Tool-Shortcut $toolName $category
"""

"""
Needs the following format strings:
    tool_name="..."
"""
IDA_PLUGIN_UNINSTALL_TEMPLATE = r"""$ErrorActionPreference = 'Continue'
Import-Module vm.common -Force -DisableNameChecking

$pluginName = '{tool_name}'
VM-Uninstall-IDA-Plugin -pluginName $pluginName

"""
PIP_UNINSTALL_TEMPLATE = r"""$ErrorActionPreference = 'Continue'
Import-Module vm.common -Force -DisableNameChecking

$toolName = '{tool_name}'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

VM-Uninstall-With-Pip $toolName $category
"""


def create_zip_exe_template(packages_path, **kwargs):
    create_template(
        ZIP_EXE_TEMPLATE,
        packages_path=packages_path,
        pkg_name=kwargs.get("pkg_name"),
        version=kwargs.get("version"),
        authors=kwargs.get("authors"),
        description=kwargs.get("description"),
        tool_name=kwargs.get("tool_name"),
        category=kwargs.get("category"),
        target_url=kwargs.get("target_url"),
        target_hash=kwargs.get("target_hash"),
        console_app=kwargs.get("console_app"),
        inner_folder=kwargs.get("inner_folder"),
        arguments=kwargs.get("arguments"),
        disallow_existing=kwargs.get("disallow_existing", False),
    )


def create_installer_exe_template(packages_path, **kwargs):
    create_template(
        INSTALLER_EXE_TEMPLATE,
        uninstall_template=UNINSTALLER_EXE_TEMPLATE,
        packages_path=packages_path,
        pkg_name=kwargs.get("pkg_name"),
        version=kwargs.get("version"),
        authors=kwargs.get("authors"),
        description=kwargs.get("description"),
        tool_name=kwargs.get("tool_name"),
        category=kwargs.get("category"),
        target_url=kwargs.get("target_url"),
        target_hash=kwargs.get("target_hash"),
        target_file=kwargs.get("target_file"),
        disallow_existing=kwargs.get("disallow_existing", False),
    )


def create_node_template(packages_path, **kwargs):
    create_template(
        NODE_TEMPLATE,
        nuspec_template=NUSPEC_TEMPLATE_NODE,
        packages_path=packages_path,
        pkg_name=kwargs.get("pkg_name"),
        version=kwargs.get("version"),
        authors=kwargs.get("authors"),
        description=kwargs.get("description"),
        tool_name=kwargs.get("tool_name"),
        category=kwargs.get("category"),
        arguments=kwargs.get("arguments"),
        disallow_existing=kwargs.get("disallow_existing", False),
    )


def create_metapackage_template(packages_path, **kwargs):
    create_template(
        METAPACKAGE_TEMPLATE,
        nuspec_template=NUSPEC_TEMPLATE_METAPACKAGE,
        uninstall_template=METAPACKAGE_UNINSTALL_TEMPLATE,
        packages_path=packages_path,
        pkg_name=kwargs.get("pkg_name"),
        version=kwargs.get("version"),
        authors=kwargs.get("authors"),
        description=kwargs.get("description"),
        tool_name=kwargs.get("tool_name"),
        category=kwargs.get("category"),
        dependency=kwargs.get("dependency"),
        shim_path=kwargs.get("shim_path"),
        disallow_existing=kwargs.get("disallow_existing", False),
    )


def create_single_exe_template(packages_path, **kwargs):
    create_template(
        SINGLE_EXE_TEMPLATE,
        packages_path=packages_path,
        pkg_name=kwargs.get("pkg_name"),
        version=kwargs.get("version"),
        authors=kwargs.get("authors"),
        description=kwargs.get("description"),
        tool_name=kwargs.get("tool_name"),
        category=kwargs.get("category"),
        arguments=kwargs.get("arguments"),
        target_url=kwargs.get("target_url"),
        target_hash=kwargs.get("target_hash"),
        console_app=kwargs.get("console_app"),
        disallow_existing=kwargs.get("disallow_existing", False),
    )


def create_single_ps1_template(packages_path, **kwargs):
    create_template(
        SINGLE_PS1_TEMPLATE,
        packages_path=packages_path,
        pkg_name=kwargs.get("pkg_name"),
        version=kwargs.get("version"),
        authors=kwargs.get("authors"),
        description=kwargs.get("description"),
        tool_name=kwargs.get("tool_name"),
        category=kwargs.get("category"),
        target_url=kwargs.get("target_url"),
        target_hash=kwargs.get("target_hash"),
        disallow_existing=kwargs.get("disallow_existing", False),
    )


def create_ida_plugin_template(packages_path, **kwargs):
    create_template(
        IDA_PLUGIN_TEMPLATE,
        uninstall_template=IDA_PLUGIN_UNINSTALL_TEMPLATE,
        packages_path=packages_path,
        pkg_name=kwargs.get("pkg_name"),
        version=kwargs.get("version"),
        authors=kwargs.get("authors"),
        description=kwargs.get("description"),
        tool_name=kwargs.get("tool_name"),
        category=kwargs.get("category") or "IDA Plugins",
        target_url=kwargs.get("target_url"),
        target_hash=kwargs.get("target_hash"),
        disallow_existing=kwargs.get("disallow_existing", False),
    )


def create_pip_template(packages_path, **kwargs):
    create_template(
        PIP_TEMPLATE,
        nuspec_template=NUSPEC_TEMPLATE_PIP,
        uninstall_template=PIP_UNINSTALL_TEMPLATE,
        packages_path=packages_path,
        pkg_name=kwargs.get("pkg_name"),
        version=kwargs.get("version"),
        authors=kwargs.get("authors"),
        description=kwargs.get("description"),
        tool_name=kwargs.get("tool_name"),
        category=kwargs.get("category"),
        arguments=kwargs.get("arguments"),
        disallow_existing=kwargs.get("disallow_existing", False),
    )


def create_template(
    template="",
    nuspec_template=NUSPEC_TEMPLATE,
    uninstall_template=GENERIC_UNINSTALL_TEMPLATE,
    packages_path="",
    pkg_name="",
    version="",
    authors="",
    description="",
    tool_name="",
    category="",
    target_url="",
    target_hash="",
    target_file="",
    shim_path="",
    dependency="",
    console_app="false",
    inner_folder="false",
    arguments="",
    disallow_existing=False,
):
    real_packages_root = os.path.realpath(packages_path)
    pkg_path = os.path.join(packages_path, f"{pkg_name}.vm")
    real_pkg_path = os.path.realpath(pkg_path)
    if os.path.dirname(real_pkg_path) != real_packages_root:
        raise ValueError(f"Package path escapes packages directory: {pkg_name!r}")

    if disallow_existing and os.path.exists(real_pkg_path):
        raise FileExistsError(f"Package directory already exists: {pkg_path}")

    try:
        os.makedirs(pkg_path)
    except FileExistsError:
        logger.debug(f"Directory already exists: {pkg_path}")

    tools_path = os.path.join(pkg_path, "tools")
    try:
        os.makedirs(tools_path)
    except FileExistsError:
        logger.debug(f"Directory already exists: {tools_path}")

    resolved_version = package_version(version) or "0.0.0"
    with open(os.path.join(pkg_path, NUSPEC_TEMPLATE_NAME.format(pkg_name)), "w", encoding="utf-8") as f:
        f.write(
            nuspec_template.format(
                pkg_name=xml_field_escape(pkg_name),
                version=xml_field_escape(resolved_version),
                authors=xml_field_escape(authors),
                description=xml_field_escape(description),
                dependency=xml_field_escape(dependency),
                dependency_version=xml_field_escape(version),
                category=xml_field_escape(category),
            )
        )

    safe_console_app = console_app if console_app in ("false", "true") else "false"
    safe_inner_folder = inner_folder if inner_folder in ("false", "true") else "false"

    with open(os.path.join(tools_path, INSTALL_TEMPLATE_NAME), "w", encoding="utf-8") as f:
        f.write(
            template.format(
                tool_name=ps_quote_escape(tool_name),
                version=ps_quote_escape(version),
                arguments=ps_quote_escape(arguments),
                target_url=ps_quote_escape(target_url),
                target_hash=ps_quote_escape(target_hash),
                target_file=ps_quote_escape(target_file),
                shim_path=ps_quote_escape(shim_path),
                console_app=safe_console_app,
                inner_folder=safe_inner_folder,
            )
        )

    with open(os.path.join(tools_path, UNINSTALL_TEMPLATE_NAME), "w", encoding="utf-8") as f:
        f.write(uninstall_template.format(tool_name=ps_quote_escape(tool_name)))


def get_script_directory():
    path = os.path.realpath(sys.argv[0])
    if os.path.isdir(path):
        return path
    else:
        return os.path.dirname(path)


# dict[str, dict[str, any]]
TYPES = {
    "IDA_PLUGIN": {
        "cb": create_ida_plugin_template,
        "doc": "An .py or .dll file that is downloaded to the plugins directory to install it as an IDA plugin",
        "example": "<url>/plugin_file.dll",
        "arguments": [
            "pkg_name",
            "version",
            "authors",
            "description",
            "tool_name",
            "target_url",
            "target_hash",
        ],
    },
    "ZIP_EXE": {
        "cb": create_zip_exe_template,
        "doc": "An executable tool distributed in a ZIP file",
        "example": "<url>/tool.zip",
        "arguments": [
            "pkg_name",
            "version",
            "authors",
            "description",
            "tool_name",
            "category",
            "target_url",
            "target_hash",
        ],
    },
    "INSTALLER_EXE": {
        "cb": create_installer_exe_template,
        "doc": "An installer distributed as an EXE file",
        "example": "<url>/tool.exe",
        "arguments": [
            "pkg_name",
            "version",
            "authors",
            "description",
            "tool_name",
            "category",
            "target_url",
            "target_hash",
            "target_file",
        ],
    },
    "NODE": {
        "cb": create_node_template,
        "doc": "An tool from the JavaScript Package Registry installed with npm",
        "example": "npm install -g obfuscator-io-deobfuscator",
        "arguments": [
            "pkg_name",
            "version",
            "authors",
            "description",
            "tool_name",
            "category",
        ],
    },
    "SINGLE_EXE": {
        "cb": create_single_exe_template,
        "doc": "An executable tool distributed via direct/raw download",
        "example": "<url>/tool.exe",
        "arguments": [
            "pkg_name",
            "version",
            "authors",
            "description",
            "tool_name",
            "category",
            "target_url",
            "target_hash",
            "console_app",
        ],
    },
    "SINGLE_PS1": {
        "cb": create_single_ps1_template,
        "doc": "A PowerShell script distributed via direct/raw download",
        "example": "<url>/script.ps1",
        "arguments": [
            "pkg_name",
            "version",
            "authors",
            "description",
            "tool_name",
            "category",
            "target_url",
            "target_hash",
        ],
    },
    "METAPACKAGE": {
        "cb": create_metapackage_template,
        "doc": "Install and configure existing packages via dependencies",
        "example": "Install a <tool> already available via chocolatey.org",
        "arguments": [
            "pkg_name",
            "version",
            "authors",
            "description",
            "tool_name",
            "category",
            "dependency",
            "shim_path",
        ],
    },
    "PIP": {
        "cb": create_pip_template,
        "doc": "A Python package installed with pip",
        "example": "py3 -m pip install magika==0.5.0",
        "arguments": [
            "pkg_name",
            "version",
            "authors",
            "description",
            "tool_name",
            "category",
        ],
    },
}


def set_placeholder_data(args):
    for arg in TYPES.get(args.type)["arguments"]:
        # set placeholder data for unset arguments
        if not getattr(args, arg):
            placeholder = f"{arg.replace('_', '-')}-CHANGE-ME"
            setattr(args, arg, placeholder)
    return args


def have_all_required_args(type_, args):
    typ = TYPES.get(type_)
    required_args = typ["arguments"]
    for required_arg in required_args:
        if not args.get(required_arg):
            print(f"{type_}: {typ['doc']}, e.g., {typ['example']}", file=sys.stderr)
            print(f" missing argument: {required_arg}", file=sys.stderr)
            print(f" requires: {', '.join(required_args)}", file=sys.stderr)
            return False
    return True


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]

    epilog = textwrap.dedent(
        """
    Example usage:
      Show available package template types
       %(prog)s --type

      Show required arguments for tool distributed in a ZIP file (ZIP_EXE template)
       %(prog)s --type ZIP_EXE

      Create package template for tool distributed in a ZIP file
       %(prog)s --type ZIP_EXE --pkg_name new-tool --version 1.0.0 --authors 'Alice, Bob' ...

      Create package template files for a METAPACKAGE using placeholder data
       %(prog)s --type METAPACKAGE --raw
    """
    )
    parser = argparse.ArgumentParser(
        description="A CLI tool to create package templates.",
        epilog=epilog,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        allow_abbrev=False,
    )
    parser.add_argument(
        "--type",
        required=True,
        type=str,
        choices=TYPES.keys(),
        nargs="?",
        help="Installation template type, see descriptions via %(prog)s --type",
    )
    parser.add_argument(
        "--raw", action="store_true", help="Create package files like .nuspec with raw placeholder data"
    )
    parser.add_argument(
        "--disallow_existing",
        action="store_true",
        help="Fail if the target package directory already exists",
    )
    parser.add_argument(
        "--pkg_name", type=str.lower, default="", help="Package name without suffix (i.e., no '.vm' needed)"
    )
    parser.add_argument("--version", type=str, default="", help="Tool's version number")
    parser.add_argument("--authors", type=str, default="", help="Comma separated list of authors for tool")
    parser.add_argument(
        "--tool_name",
        type=str,
        default="",
        help="Name of tool (usually the file name with the '.exe') or plugin (the .py or .dll plugin file)",
    )
    parser.add_argument("--category", type=str, default="", choices=[""] + CATEGORIES, help="Category for tool")
    parser.add_argument("--description", type=str, default="", help="Description for tool")
    parser.add_argument("--dependency", type=str, default="", help="Metapackage dependency")
    parser.add_argument("--target_url", type=str, default="", help="URL to target file (zip or executable)")
    parser.add_argument("--target_hash", type=str, default="", help="SHA256 hash of target file (zip or executable)")
    parser.add_argument("--target_file", type=str, default="", help="EXE name/path under the installed tool folder")
    parser.add_argument("--shim_path", type=str, default="", help="Metapackage shim path")
    parser.add_argument(
        "--console_app",
        type=str,
        default="false",
        choices=["false", "true"],
        help=(
            "The tool is a console application, the shortcut should run it with "
            "`cmd /K $toolPath --help` to be able to see the output."
        ),
    )
    parser.add_argument(
        "--inner_folder",
        type=str,
        default="false",
        choices=["false", "true"],
        help="The ZIP file unzip to a single folder that contains all the tools.",
    )
    parser.add_argument(
        "--arguments", type=str, required=False, default="", help="Command-line arguments for the execution"
    )
    args = parser.parse_args(args=argv)

    if args.type is None:
        print("No type provided, available options are:")
        print(f"{'type'.ljust(15)} {'description'.ljust(62)} {'example'}")
        for k, t in TYPES.items():
            print(f"{k.ljust(15)} {t['doc'].ljust(62)} {t['example']}")
        return 0

    if args.type == "IDA_PLUGIN" and not args.category:
        args.category = "IDA Plugins"

    if args.raw:
        args = set_placeholder_data(args)
    else:
        if not have_all_required_args(args.type, args.__dict__):
            return 2
        try:
            validate_template_inputs(args.type, vars(args))
        except ValueError as exc:
            logger.error("Validation error: %s", exc)
            return 2

    root_dir = os.path.dirname(os.path.dirname(get_script_directory()))
    packages_path = os.path.join(root_dir, "packages")

    create_type_template_cb = TYPES.get(args.type)["cb"]
    pkg_type = args.type
    del args.type

    try:
        create_type_template_cb(packages_path, **vars(args))
    except (ValueError, FileExistsError) as exc:
        logger.error("Failed to create %s package template: %s", pkg_type, exc)
        return 2

    return 0


if __name__ == "__main__":
    sys.exit(main())
