$ErrorActionPreference = 'Stop'

$zipPath = "candidates.zip"
$extractDir = "candidates_extracted"
$passedFile = "passed.json"
$pkgNameRegex = '^[a-z0-9]+([._-][a-z0-9]+)*\.vm$'
$priorityOrder = @('GITHUB_URL', 'MSIXBUNDLE_URL', 'VERSION_URL', 'DYNAMIC_URL', 'DEPENDENCIES')

$expectedHash = $env:EXPECTED_SHA256
if ([string]::IsNullOrWhiteSpace($expectedHash) -or ($expectedHash -notmatch '^[a-fA-F0-9]{64}$')) {
    throw "Missing or invalid EXPECTED_SHA256 environment variable."
}

if (-not (Test-Path -LiteralPath $zipPath)) {
    throw "Candidate archive not found: $zipPath"
}

$actualHash = (Get-FileHash -LiteralPath $zipPath -Algorithm SHA256).Hash.ToLowerInvariant()
if ($actualHash -ne $expectedHash.ToLowerInvariant()) {
    throw "SHA256 mismatch on $zipPath (expected $expectedHash, got $actualHash)"
}

if (Test-Path -LiteralPath $extractDir) {
    Remove-Item -LiteralPath $extractDir -Recurse -Force
}
Expand-Archive -LiteralPath $zipPath -DestinationPath $extractDir -Force

$manifestPath = Join-Path $extractDir "manifest.json"
if (-not (Test-Path -LiteralPath $manifestPath)) {
    throw "manifest.json missing from $zipPath"
}

$manifest = @(Get-Content -LiteralPath $manifestPath -Raw -Encoding UTF8 | ConvertFrom-Json)
$root = Get-Location
$passed = New-Object Collections.Generic.List[object]

$packages = @($manifest | ForEach-Object { $_.package } | Select-Object -Unique | Sort-Object)

foreach ($package in $packages) {
    if ($package -cnotmatch $pkgNameRegex) {
        Write-Host -ForegroundColor Red "Skipping invalid package name in manifest: $package"
        continue
    }

    $pkgCandidates = @($manifest | Where-Object { $_.package -eq $package })
    foreach ($updateType in $priorityOrder) {
        $entry = $pkgCandidates | Where-Object { $_.update_type -eq $updateType } | Select-Object -First 1
        if ($null -eq $entry) {
            continue
        }

        $candidateDir = Join-Path (Join-Path $extractDir $package) $updateType
        $nuspecSrc = Join-Path $candidateDir "$package.nuspec"
        $installSrc = Join-Path (Join-Path $candidateDir "tools") "chocolateyinstall.ps1"
        $pkgTargetDir = Join-Path (Join-Path $root "packages") $package

        $installSucceeded = $false
        try {
            Copy-Item -LiteralPath $nuspecSrc -Destination (Join-Path $pkgTargetDir "$package.nuspec") -Force
            if (Test-Path -LiteralPath $installSrc) {
                Copy-Item -LiteralPath $installSrc -Destination (Join-Path (Join-Path $pkgTargetDir "tools") "chocolateyinstall.ps1") -Force
            }

            $testInstallScript = Join-Path (Join-Path (Join-Path $root "scripts") "test") "test_install.ps1"
            & $testInstallScript -max_tries 1 $package *>$null
            $installSucceeded = ($LASTEXITCODE -eq 0)
        } catch {
            $installSucceeded = $false
        } finally {
            Set-Location $root
            & git checkout -- "packages/$package" | Out-Null
            & git clean -fd "packages/$package" | Out-Null
            Remove-Item -LiteralPath (Join-Path $root "built_pkgs") -Recurse -Force -ErrorAction SilentlyContinue
        }

        if ($installSucceeded) {
            Write-Host "$package $($entry.version) - SUCCEEDED ($updateType)"
            $passed.Add([PSCustomObject]@{
                package     = [string]$package
                update_type = [string]$updateType
            })
            break
        } else {
            Write-Host "$package $($entry.version) - testing FAILED ($updateType)"
        }
    }
}

if ($passed.Count -eq 0) {
    "[]" | Out-File -FilePath $passedFile -Encoding utf8
} else {
    ConvertTo-Json -InputObject @($passed.ToArray()) | Out-File -FilePath $passedFile -Encoding utf8
}
Exit 0
