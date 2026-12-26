# PyInstaller : ScreenRic avec Python, Qt et FFmpeg, pour Windows et macOS. Lancer packaging/icon.py avant.
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files

root = Path(SPECPATH).parent
icon = str(root / "build" / "icon.png")
version = next(line.split('"')[1] for line in (root / "pyproject.toml").read_text().splitlines()
               if line.startswith("version"))

about = None
if sys.platform == "win32":  # ce que Windows affiche dans Propriétés > Détails
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable,
                                                     VarFileInfo, VarStruct, VSVersionInfo)
    numbers = (*map(int, version.split(".")), 0)
    about = VSVersionInfo(ffi=FixedFileInfo(filevers=numbers, prodvers=numbers), kids=[
        StringFileInfo([StringTable("040C04B0", [StringStruct(k, v) for k, v in {
            "CompanyName": "MUPUNU InformatiX", "FileDescription": "ScreenRic", "ProductName": "ScreenRic",
            "FileVersion": version, "ProductVersion": version, "LegalCopyright": "MUPUNU InformatiX"}.items()])]),
        VarFileInfo([VarStruct("Translation", [0x040C, 1200])])])

a = Analysis(
    [str(root / "packaging" / "app.py")],
    pathex=[str(root)],
    datas=[(str(root / "screenric" / "fonts"), "screenric/fonts"), (str(root / "screenric" / "ui" / "*.svg"), "screenric/ui"),
           (str(root / "screenric" / "engine" / "*"), "screenric/engine"),  # packaging/build-engine.sh avant
           (str(root / "screenric" / "voices"), "screenric/voices"),
           (str(root / "LICENSE"), "."), *collect_data_files("soundcard"), *collect_data_files("imageio_ffmpeg")],
    hiddenimports=["soundcard"],
    excludes=["tkinter", "gi", "PIL"],
)
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="ScreenRic", console=False, icon=icon, version=about)
files = COLLECT(exe, a.binaries, a.datas, name="ScreenRic")
if sys.platform == "darwin":
    app = BUNDLE(files, name="ScreenRic.app", icon=icon, version=version, bundle_identifier="com.mupunu.screenric",
                 info_plist={
                     "NSMicrophoneUsageDescription": "ScreenRic enregistre ta voix avec la vidéo.",
                     "NSCameraUsageDescription": "ScreenRic montre ta webcam dans une bulle.",
                     "NSScreenCaptureUsageDescription": "ScreenRic enregistre ton écran.",
                     "NSHumanReadableCopyright": "MUPUNU InformatiX",
                     "NSHighResolutionCapable": True,
                 })
