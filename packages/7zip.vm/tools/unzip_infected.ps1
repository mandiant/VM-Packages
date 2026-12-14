# Handler for the 'unzip "infected"' right-click menu entry added by 7zip.vm.
# The archive path is received as a single argument and passed directly to 7z.exe, so the
# path is never parsed by cmd.exe. cmd.exe expands %VARIABLES% inside a quoted "%1",
# which lets a crafted file or folder name inject commands.
# The 7z.exe path is passed in by the install script instead of being built from
# ${Env:ProgramFiles}: when the menu entry is used from a 32-bit program, the 32-bit
# PowerShell runs and ${Env:ProgramFiles} points to "Program Files (x86)".
param (
    [Parameter(Mandatory=$true, Position=0)]
    [string] $sevenZipPath,
    [Parameter(Mandatory=$true, Position=1)]
    [string] $archivePath
)

$outputDir = [System.IO.Path]::GetDirectoryName($archivePath)

# Test integrity of the archive (which also checks that the password is correct) before extraction.
& $sevenZipPath t -pinfected '--' $archivePath
if ($LASTEXITCODE -ne 0) {
    $shell = New-Object -ComObject WScript.Shell
    $shell.Popup("The password is not 'infected' or the archive is corrupted!!", 0, '7z Error', 0) | Out-Null
    exit $LASTEXITCODE
}

& $sevenZipPath x -pinfected "-o$outputDir" '--' $archivePath
exit $LASTEXITCODE
