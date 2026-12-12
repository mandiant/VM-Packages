$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$extensionId = 'ms-toolsai.jupyter'
$extensionVersion = '2024.6.2024060601'
$executablePath = Join-Path ${Env:ProgramFiles} "\Microsoft VS Code\bin\code.cmd" -Resolve

# Suppress Node.js deprecation/experimental warnings on stderr (e.g. DEP0169),
# which PowerShell treats as fatal errors when ErrorActionPreference is Stop.
$env:NODE_NO_WARNINGS = '1'
& $executablePath --install-extension $extensionId '@' $extensionVersion
if ($LASTEXITCODE -ne 0) {
    throw "Failed to install VS Code extension '$extensionId' (exit code: $LASTEXITCODE)"
}
