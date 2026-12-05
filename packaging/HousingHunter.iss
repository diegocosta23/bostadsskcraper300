#define AppName "Housing Hunter"
#define AppVersion "0.1.0"
#define AppPublisher "Housing Hunter"

[Setup]
AppId={{D1F54AA5-EA75-4BA2-83AE-391E7C3FD5A8}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\Housing Hunter
DefaultGroupName={#AppName}
UninstallDisplayIcon={app}\HousingHunter.exe
OutputDir=..\dist\installer
OutputBaseFilename=Housing-Hunter-Setup-{#AppVersion}-x64
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
Uninstallable=yes
CloseApplications=yes
RestartApplications=no

[Files]
Source: "..\dist\HousingHunter\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\HousingHunter.exe"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\HousingHunter.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Skapa en genväg på skrivbordet"; GroupDescription: "Genvägar:"

[Run]
Filename: "{app}\HousingHunter.exe"; Description: "Starta {#AppName}"; Flags: postinstall nowait skipifsilent

; User data is stored under %APPDATA%\HousingHunter and is intentionally preserved on uninstall.
