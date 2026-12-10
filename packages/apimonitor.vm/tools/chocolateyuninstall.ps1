$ErrorActionPreference = 'Continue'
Import-Module vm.common -Force -DisableNameChecking

$toolName = 'apimonitor'
$toolName32 = 'apimonitor-x86'
$toolName64 = 'apimonitor-x64'
$category = VM-Get-Category($MyInvocation.MyCommand.Definition)

VM-Remove-Tool-Shortcut $toolName32 $category
VM-Remove-Tool-Shortcut $toolName64 $category
Uninstall-BinFile -Name $toolName32
Uninstall-BinFile -Name $toolName64
VM-Uninstall $toolName $category
