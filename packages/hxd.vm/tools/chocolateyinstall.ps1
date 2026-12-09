$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

$toolName = 'HxD'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

$zipUrl = 'https://web.archive.org/web/20261106172920id_/https://mh-nexus.de/downloads/HxDSetup.zip'
$zipSha256 = '5065041c7b03c24b9533a5b32b33db58f2b4924cd84bed41834ff2db51c1cb7c'

$toolDir = Join-Path ${Env:ProgramFiles} $toolName
$executablePath = Join-Path $toolDir 'HxD.exe'

VM-Install-With-Installer -toolName $toolName -category $category -fileType 'EXE' -silentArgs '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-' -executablePath $executablePath -url $zipUrl -sha256 $zipSha256

VM-Add-To-Right-Click-Menu $toolName $toolName "`"$executablePath`" `"%1`"" "$executablePath"
