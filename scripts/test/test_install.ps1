# Build the packages in the 'packages' directory (or lnk to directory) given as
# argument (or all if none provided) into the 'built_pkgs'.
# Install the built packages.
# If a package install fails and the $all switch is not provided,
# the rest of the packages are not installed.

# Examples
## ./test_install
## ./test_install '7zip.vm 010editor.vm'
## ./test_install -all

param ([string] $package_names=$null, [int] $max_tries=2, [switch] $all)

# Error Code Definitions
# ----------------------
# 0: operation was successful, no issues detected
# 1605: software is not installed
# 1614: product is uninstalled
# 1641: success, reboot initiated
# 3010: success, reboot required
# other (not listed): likely an error has occurred
$validExitCodes = @(0, 1605, 1614, 1641, 3010)
$packages_dir_name = 'packages'
$built_pkgs_dir_name = 'built_pkgs'
$result_file = "success_failure.json"
$pkgNameRegex = '^[a-z0-9]+([._-][a-z0-9]+)*\.vm$'


$root = Get-Location
$built_pkgs_dir = New-Item -ItemType Directory -Force $built_pkgs_dir_name
# Delete previously built packages to avoid testing old packages
Remove-Item "$built_pkgs_dir\*" -Force -ErrorAction SilentlyContinue | Out-Null

$packages_dir = (Get-Item "$packages_dir_name*")[0]
if ($packages_dir.Extension -eq ".lnk") {
    $shell = New-Object -ComObject WScript.Shell
    $packages_dir = $shell.CreateShortcut($packages_dir).TargetPath
}

if ($package_names) {
    $packages = @($package_names -split '\s+' | Where-Object { $_ })
} else {
    $packages = @(Get-ChildItem -Path $packages_dir | Select-Object -ExpandProperty Name)
}

foreach ($pkg in $packages) {
    if ($pkg -cnotmatch $pkgNameRegex) {
        Write-Host -ForegroundColor Red "[ERROR] Invalid package directory name: $pkg"
        Exit 1
    }
}

$isWin2025 = $env:MATRIX_OS -eq "windows-2025"

foreach ($package in $packages) {
    if ($package -eq "nodejs.vm" -and $isWin2025) {
        Write-Host "[WARN] Skipping packing nodejs.vm in loop on windows-2025. We will handle it separately."
        continue
    }
    Set-Location "$packages_dir\$package"
    choco pack -y -out $built_pkgs_dir
    if ($LASTEXITCODE -ne 0) {
        Set-Location $root
        Exit 1
    }
}

# Special handling for nodejs.vm on windows-2025
if ($isWin2025) {
    Write-Host "Detected Windows Server 2025. Preparing modified nodejs.vm to satisfy dependencies..."
    $nodejs_dir = "$packages_dir\nodejs.vm"
    $nuspec_path = "$nodejs_dir\nodejs.vm.nuspec"

    if (Test-Path $nuspec_path) {
        $nuspec_content = Get-Content $nuspec_path
        $new_content = $nuspec_content | Where-Object { $_ -notmatch 'id="nodejs"' }

        $backup_path = "$nuspec_path.bak"
        Copy-Item $nuspec_path $backup_path -Force
        try {
            $new_content | Out-File -FilePath $nuspec_path -Encoding utf8
            Push-Location $nodejs_dir
            try {
                choco pack -y -out $built_pkgs_dir
            } finally {
                Pop-Location
            }
        } finally {
            if (Test-Path $backup_path) {
                Move-Item $backup_path $nuspec_path -Force
            }
        }
    }
}

$exclude_tests = @("installer.vm", "idapro.vm")
if ($env:MATRIX_OS -eq "windows-2025") {
    $exclude_tests += "nodejs.vm"
}


$failures = New-Object Collections.Generic.List[string]
$failed = 0
$success = 0

$built_pkgs = Get-ChildItem $built_pkgs_dir | ForEach-Object { ([regex]::match($_.BaseName, '(.*?[.](?:vm)).*').Groups[1].Value) } | Where-Object { $_ -notin $exclude_tests }
Set-Location $built_pkgs_dir
foreach ($package in $built_pkgs) {
    $packageFailed = $false
    # We try to install the package several times (with a minute interval) to prevent transient failures
    for ($tries = 1; $tries -le $max_tries; $tries += 1) {

        # install looks for a nuspec with the same version as the installed one
        # upgrade installs the last found version (even if the package is not installed)
        choco upgrade $package -y -r -s "'.;https://www.myget.org/F/vm-packages/api/v2;https://community.chocolatey.org/api/v2/'" --no-progress --force
        if ($validExitCodes -contains $LASTEXITCODE) {
            $success += 1
            break
        } elseif ($tries -lt $max_tries) {
            Write-Host -ForegroundColor Yellow "[WARN] Failed to install $package - Try $tries"
            Start-Sleep -Seconds 60
        } else {
            Write-Host -ForegroundColor Red "[ERROR] Failed to install $package - Try $tries"
            $failed += 1
            $failures.Add($package)
            $packageFailed = $true
        }
    }
    if ($packageFailed -and (-not $all.IsPresent)) {
        break
    }
}

# Restore the original location
Set-Location $root

Write-Host -ForegroundColor Green "`nSUCCESS:$success"
Write-Host -ForegroundColor Red "FAILURE:$failed"

Write-Host "`nWriting success/failure/total and failing packages to $result_file"
$resultPayload = [ordered]@{
    success  = $success
    failure  = $failed
    total    = $packages.Count
    failures = @($failures)
}
$resultPayload | ConvertTo-Json | Out-File -FilePath $result_file -Encoding utf8

if ($failed) { Exit 1 }
# Return 0 to avoid valid exit codes to fail the test
Exit 0
