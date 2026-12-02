$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = 'yara-x'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

$zipUrl = 'https://github.com/VirusTotal/yara-x/releases/download/v1.25.0/yara-x-v1.25.0-x86_64-pc-windows-msvc.zip'
$zipSha256 = '9798c3bcb81652df005f00b9b72e92732c998e925a2973dbd2558ad6f5ccc0ea'

VM-Install-From-Zip $toolName $category $zipUrl -zipSha256 $zipSha256 -consoleApp $true -executableName 'yr.exe'
