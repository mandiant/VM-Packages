$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = 'upx'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

$zipUrl = "https://github.com/upx/upx/releases/download/v5.3.1/upx-5.3.1-win32.zip"
$zipSha256 = "2241ad04f82f801ba47aa58c3fe8a01e9ea3235389b1950122bf2c0e2585787f"
$zipUrl_64 = 'https://github.com/upx/upx/releases/download/v5.3.1/upx-5.3.1-win64.zip'
$zipSha256_64 = '9ff51d1646153b33e8c595b02a4f042fe76be6e7f0abcb752918373ac1f9af04'

VM-Install-From-Zip $toolName $category $zipUrl -zipSha256 $zipSha256 -zipUrl_64 $zipUrl_64 -zipSha256_64 $zipSha256_64 -consoleApp $true -innerFolder $true
