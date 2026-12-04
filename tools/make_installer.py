"""Wraps dist/K7 COMMAND.exe into dist/K7-COMMAND-Setup.exe using Windows' built-in IExpress."""
import os
import shutil
import subprocess
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, ROOT)
from k7.config import APP_VERSION  # noqa: E402

DIST = os.path.join(ROOT, "dist")
STAGE = os.path.join(ROOT, "build", "installer")
EXE = os.path.join(DIST, "K7 COMMAND.exe")
TARGET = os.path.join(DIST, "K7-COMMAND-Setup.exe")

if not os.path.exists(EXE):
    sys.exit("dist\\K7 COMMAND.exe not found - build the EXE first")

shutil.rmtree(STAGE, ignore_errors=True)
os.makedirs(STAGE)
shutil.copy2(EXE, STAGE)
for f in ("install.cmd", "uninstall.ps1"):
    shutil.copy2(os.path.join(ROOT, "tools", "installer", f), STAGE)
with open(os.path.join(ROOT, "tools", "installer", "install.ps1"), encoding="utf-8") as f:
    ps = f.read().replace("__VERSION__", APP_VERSION)
with open(os.path.join(STAGE, "install.ps1"), "w", encoding="utf-8-sig") as f:
    f.write(ps)

files = ["K7 COMMAND.exe", "install.ps1", "install.cmd", "uninstall.ps1"]
sed = f"""[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=0
HideExtractAnimation=0
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=%InstallPrompt%
DisplayLicense=%DisplayLicense%
FinishMessage=%FinishMessage%
TargetName=%TargetName%
FriendlyName=%FriendlyName%
AppLaunched=%AppLaunched%
PostInstallCmd=%PostInstallCmd%
AdminQuietInstCmd=%AdminQuietInstCmd%
UserQuietInstCmd=%UserQuietInstCmd%
SourceFiles=SourceFiles
[Strings]
InstallPrompt=
DisplayLicense=
FinishMessage=
TargetName={TARGET}
FriendlyName=K7 COMMAND {APP_VERSION} Setup
AppLaunched=cmd /c install.cmd
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
""" + "".join(f'FILE{i}="{name}"\n' for i, name in enumerate(files)) + f"""[SourceFiles]
SourceFiles0={STAGE}\\
[SourceFiles0]
""" + "".join(f"%FILE{i}%=\n" for i in range(len(files)))

sed_path = os.path.join(ROOT, "build", "k7_setup.sed")
with open(sed_path, "w", encoding="mbcs" if os.name == "nt" else "utf-8") as f:
    f.write(sed)
if os.path.exists(TARGET):
    os.remove(TARGET)
iexpress = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "System32", "iexpress.exe")
r = subprocess.run([iexpress, "/N", "/Q", sed_path])
if not os.path.exists(TARGET):
    sys.exit(f"IExpress failed (code {r.returncode})")
print("Setup ready:", TARGET, f"{os.path.getsize(TARGET) // (1024 * 1024)} MB")
