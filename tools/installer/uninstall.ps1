# K7 COMMAND uninstaller. Your settings stay in %APPDATA%\K7Command (delete that folder to remove them too).
$dst = Join-Path $env:LOCALAPPDATA 'Programs\K7 COMMAND'
Get-Process -Name 'K7 COMMAND' -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 500
$dirs = @([Environment]::GetFolderPath('Desktop'), (Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'))
foreach ($d in $dirs) { Remove-Item (Join-Path $d 'K7 COMMAND.lnk') -Force -ErrorAction SilentlyContinue }
Remove-Item 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\K7COMMAND' -Recurse -Force -ErrorAction SilentlyContinue
Remove-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Run' -Name 'K7Command' -ErrorAction SilentlyContinue
Start-Process cmd -ArgumentList "/c timeout /t 2 >nul & rmdir /s /q `"$dst`"" -WindowStyle Hidden
