$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = 'hayabusa'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

$zipUrl = "https://github.com/Yamato-Security/hayabusa/releases/download/v4.7.0/hayabusa-4.7.0-win-x64.zip"
$zipSha256 = 'c8ddccb0b420a84c0577ce2a90b2d5c8dccf49073d64ef8b66649b47ba6bcdb5'

$executableName = $toolName.ToLower() + "-4.7.0-win-x64.exe"

VM-Install-From-Zip $toolName $category $zipUrl -zipSha256 $zipSha256 -consoleApp $true -innerFolder $false -executableName $executableName
