$ErrorActionPreference = 'Continue'
Import-Module vm.common -Force -DisableNameChecking

$toolName = 'HxD'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

VM-Remove-From-Right-Click-Menu $toolName
VM-Uninstall-With-Uninstaller $toolName $category 'EXE' '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-'
VM-Uninstall $toolName $category
