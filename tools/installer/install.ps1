# K7 COMMAND installer (runs from the self-extracting setup)
$ErrorActionPreference = 'Stop'
$src = Split-Path -Parent $MyInvocation.MyCommand.Path
$dst = Join-Path $env:LOCALAPPDATA 'Programs\K7 COMMAND'

# close a running copy (installed build or source build)
Get-Process -Name 'K7 COMMAND' -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 700

New-Item -ItemType Directory -Force -Path $dst | Out-Null
Copy-Item (Join-Path $src 'K7 COMMAND.exe') $dst -Force
Copy-Item (Join-Path $src 'uninstall.ps1') $dst -Force
$exe = Join-Path $dst 'K7 COMMAND.exe'

# shortcuts: desktop + start menu
$ws = New-Object -ComObject WScript.Shell
$dirs = @([Environment]::GetFolderPath('Desktop'), (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'))
foreach ($d in $dirs) {
    $l = $ws.CreateShortcut((Join-Path $d 'K7 COMMAND.lnk'))
    $l.TargetPath = $exe
    $l.WorkingDirectory = $dst
    $l.IconLocation = "$exe,0"
    $l.Description = 'K7 COMMAND - voice control'
    $l.Save()
}

# show in Windows "Apps" list with an uninstaller
$key = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\K7COMMAND'
New-Item -Path $key -Force | Out-Null
Set-ItemProperty $key -Name DisplayName -Value 'K7 COMMAND'
Set-ItemProperty $key -Name DisplayVersion -Value '__VERSION__'
Set-ItemProperty $key -Name Publisher -Value 'K7'
Set-ItemProperty $key -Name DisplayIcon -Value $exe
Set-ItemProperty $key -Name InstallLocation -Value $dst
Set-ItemProperty $key -Name UninstallString -Value ("powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"" + (Join-Path $dst 'uninstall.ps1') + "`"")
Set-ItemProperty $key -Name NoModify -Value 1 -Type DWord
Set-ItemProperty $key -Name NoRepair -Value 1 -Type DWord

Start-Process -FilePath $exe -WorkingDirectory $dst
