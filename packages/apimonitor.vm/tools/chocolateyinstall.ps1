$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

try {
  VM-Remove-PreviousZipPackage ${Env:chocolateyPackageFolder}

  $toolName = 'apimonitor'
  $category = VM-Get-Category($MyInvocation.MyCommand.Definition)
  $shortcutDir = Join-Path ${Env:TOOL_LIST_DIR} $category
  $toolDir = Join-Path ${Env:RAW_TOOLS_DIR} $toolName

  $packageArgs = @{
    packageName   = ${Env:ChocolateyPackageName}
    unzipLocation = $toolDir
    url           = 'https://archive.org/download/api-monitor-v2r13-setup-x86/api-monitor-v2r13-x86-x64.zip'
    checksum      = 'd045e45f523a6c0c7a2a8e06831f4b2d705fb84f4995791b5a70b28424a49d2b'
    checksumType  = 'sha256'
  }
  Install-ChocolateyZipPackage @packageArgs
  VM-Assert-Path $toolDir

  # Flatten the inner folder from the zip so files live directly in $toolDir
  $innerDir = Join-Path $toolDir 'API Monitor (rohitab.com)' -Resolve
  Copy-Item -Path "$innerDir\*" -Destination $toolDir -Recurse -Force
  Remove-Item -Path $innerDir -Recurse -Force

  $executablePath32 = Join-Path $toolDir 'apimonitor-x86.exe' -Resolve
  $shortcut32 = Join-Path $shortcutDir 'apimonitor-x86.lnk'
  Install-ChocolateyShortcut -shortcutFilePath $shortcut32 -targetPath $executablePath32 -RunAsAdmin
  VM-Assert-Path $shortcut32
  Install-BinFile -Name 'apimonitor-x86' -Path $executablePath32

  $executablePath64 = Join-Path $toolDir 'apimonitor-x64.exe' -Resolve
  $shortcut64 = Join-Path $shortcutDir 'apimonitor-x64.lnk'
  Install-ChocolateyShortcut -shortcutFilePath $shortcut64 -targetPath $executablePath64 -RunAsAdmin
  VM-Assert-Path $shortcut64
  Install-BinFile -Name 'apimonitor-x64' -Path $executablePath64
} catch {
  VM-Write-Log-Exception $_
}
