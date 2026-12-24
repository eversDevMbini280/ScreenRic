; Installateur Windows, sans droits d'administrateur. Lancer PyInstaller avant.
[Setup]
AppId={{6B0D4C52-7F0E-4B0A-9C55-5C1E2A7D9F31}
AppName=ScreenRic
AppVersion={#Version}
AppPublisher=MUPUNU InformatiX
VersionInfoVersion={#Version}
AppPublisherURL=https://github.com/eversDevMbini280/ScreenRic
DefaultDirName={autopf}\ScreenRic
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=ScreenRic-Windows
UninstallDisplayIcon={app}\ScreenRic.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"

[Files]
Source: "..\dist\ScreenRic\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\ScreenRic"; Filename: "{app}\ScreenRic.exe"
Name: "{autodesktop}\ScreenRic"; Filename: "{app}\ScreenRic.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\ScreenRic.exe"; Description: "{cm:LaunchProgram,ScreenRic}"; Flags: nowait postinstall skipifsilent
; Mise à jour depuis l'application : elle se rouvre toute seule.
Filename: "{app}\ScreenRic.exe"; Flags: nowait; Check: Relaunch

[Code]
function Relaunch: Boolean;
begin
  Result := ExpandConstant('{param:RELAUNCH|0}') = '1';
end;
