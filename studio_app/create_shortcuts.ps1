# PowerShell script to create Desktop & Start Menu shortcuts for Studio AI Video Creator
param (
    [string]$RootDir = ""
)

if (-not $RootDir) {
    $RootDir = (Get-Item $PSScriptRoot).Parent.FullName
}

$WshShell = New-Object -ComObject WScript.Shell
$DesktopPath = [System.Environment]::GetFolderPath('Desktop')
$StartMenuPath = [System.IO.Path]::Combine([System.Environment]::GetFolderPath('StartMenu'), 'Programs')

$IconPath = Join-Path $RootDir "studio_app\static\app_icon.ico"
$VbsPath = Join-Path $RootDir "run_studio_windowless.vbs"
$BatPath = Join-Path $RootDir "run_studio.bat"

$ExePath = Join-Path $RootDir "dist\StudioAI_VideoCreator\StudioAI_VideoCreator.exe"
if (Test-Path $ExePath) {
    $TargetExe = $ExePath
    $TargetArgs = ""
    $TargetWorkDir = $RootDir
} else {
    $TargetExe = "wscript.exe"
    $TargetArgs = "`"$VbsPath`""
    $TargetWorkDir = $RootDir
}

# 1. Create Desktop Shortcut
$DesktopShortcut = Join-Path $DesktopPath "Studio AI Video Creator.lnk"
$Shortcut = $WshShell.CreateShortcut($DesktopShortcut)
$Shortcut.TargetPath = $TargetExe
if ($TargetArgs) { $Shortcut.Arguments = $TargetArgs }
$Shortcut.WorkingDirectory = $TargetWorkDir
if (Test-Path $IconPath) {
    $Shortcut.IconLocation = $IconPath
}
$Shortcut.Description = "Studio Sản Xuất Video AI Tự Động Hóa 1080p & Shorts 9:16"
$Shortcut.Save()
Write-Host "[OK] Desktop Shortcut created at: $DesktopShortcut (Target: $TargetExe)"

# 2. Create Start Menu Shortcut
$StartShortcut = Join-Path $StartMenuPath "Studio AI Video Creator.lnk"
$Shortcut2 = $WshShell.CreateShortcut($StartShortcut)
$Shortcut2.TargetPath = $TargetExe
if ($TargetArgs) { $Shortcut2.Arguments = $TargetArgs }
$Shortcut2.WorkingDirectory = $TargetWorkDir
if (Test-Path $IconPath) {
    $Shortcut2.IconLocation = $IconPath
}
$Shortcut2.Description = "Studio Sản Xuất Video AI Tự Động Hóa 1080p & Shorts 9:16"
$Shortcut2.Save()
Write-Host "[OK] Start Menu Shortcut created at: $StartShortcut (Target: $TargetExe)"
