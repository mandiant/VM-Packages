$ErrorActionPreference = 'Stop'
Import-Module vm.common -Force -DisableNameChecking

try {
  $toolName = 'UniExtract'
  $category = VM-Get-Category($MyInvocation.MyCommand.Definition)

  $zipUrl = "https://github.com/Bioruebe/UniExtract2/releases/download/v2.0.0-rc.3/UniExtractRC3.zip"
  $zipSha256 = "03170680b80f2afdf824f4d700c11b8e2dac805a4d9bd3d24f53e43bd7131c3a"

  $toolDir = (VM-Install-From-Zip $toolName $category $zipUrl -zipSha256 $zipSha256 -innerFolder $true)[0]

  # Pre-populate UniExtract.ini to suppress the "First Start Assistant" GUI
  # (triggered whenever ID is empty, even with /silent), disable automatic
  # update checks (999999 = Never), and disable telemetry.
  $iniPath = Join-Path $toolDir 'UniExtract.ini' -Resolve
  $userId = [guid]::NewGuid().ToString('N').Substring(0, 25).ToUpper()
  $iniUpdates = [ordered]@{
    'ID'             = $userId
    'updateinterval' = '999999'
    'sendstats'      = '0'
  }

  $iniContent = Get-Content -Path $iniPath
  foreach ($key in $iniUpdates.Keys) {
    $value = $iniUpdates[$key]
    if ($iniContent -cmatch "^$key=") {
      $iniContent = $iniContent -creplace "^$key=.*$", "$key=$value"
    } else {
      $iniContent = $iniContent -creplace '^\[UniExtract Preferences\]', "[UniExtract Preferences]`r`n$key=$value"
    }
  }
  $iniContent | Set-Content -Path $iniPath -Encoding ASCII
} catch {
  VM-Write-Log-Exception $_
}
