$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = 'TotalRegistry'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

$exeUrl = 'https://github.com/zodiacon/TotalRegistry/releases/download/v1.4/TotalReg.exe'
$exeSha256 = '5462aad07aec9bc42d0b438724ed4e266f2e0b9b22b0da55113724bd7c39af0e'

VM-Install-Single-Exe $toolName $category $exeUrl -exeSha256 $exeSha256 -consoleApp $false
