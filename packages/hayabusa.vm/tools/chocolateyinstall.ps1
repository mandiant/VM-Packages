$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = 'hayabusa'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

$zipUrl = "https://github.com/Yamato-Security/hayabusa/releases/download/v4.5.1/hayabusa-4.5.1-win-x64.zip"
$zipSha256 = 'fb93b5c3c5b723d51ed1f8893354a1a8df627ced185e86d6c75e644fc9229eac'

$executableName = $toolName.ToLower() + "-4.5.1-win-x64.exe"

VM-Install-From-Zip $toolName $category $zipUrl -zipSha256 $zipSha256 -consoleApp $true -innerFolder $false -executableName $executableName
