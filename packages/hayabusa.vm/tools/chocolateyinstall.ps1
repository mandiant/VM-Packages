$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = 'hayabusa'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

$zipUrl = "https://github.com/Yamato-Security/hayabusa/releases/download/v4.5.2/hayabusa-4.5.2-win-x64.zip"
$zipSha256 = 'eeac5b15f40647ad478f1c2d33d41cc671eff61c718cefef1583b872fbdc4c0c'

$executableName = $toolName.ToLower() + "-4.5.2-win-x64.exe"

VM-Install-From-Zip $toolName $category $zipUrl -zipSha256 $zipSha256 -consoleApp $true -innerFolder $false -executableName $executableName
