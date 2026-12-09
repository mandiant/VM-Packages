$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = 'hcli'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

$exeUrl = 'https://github.com/HexRaysSA/ida-hcli/releases/download/v0.29.2/hcli-windows-x86_64-0.29.2.exe'
$exeSha256 = 'ed875279dd2301daeb39d97dd11bd67e4c2e0c38517018befb71edaedcc1e179'

VM-Install-Single-Exe $toolName $category $exeUrl -exeSha256 $exeSha256 -consoleApp $true -arguments '--help'
