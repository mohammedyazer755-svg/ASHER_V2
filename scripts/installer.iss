#define ProductName "ASHER"
#ifndef ProductVersion
  #define ProductVersion "1.0.0.13"
#endif
#ifndef CandidateVersion
  #define CandidateVersion "1.0.0rc13"
#endif
#define ProductPublisher "ASHER"

[Setup]
AppId={{6C68E467-DB21-4769-906C-33771DA4439F}
AppName={#ProductName}
AppVersion={#ProductVersion}
AppPublisher={#ProductPublisher}
DefaultDirName={localappdata}\Programs\ASHER
DefaultGroupName=ASHER
PrivilegesRequired=lowest
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
OutputDir=..\artifacts\release
OutputBaseFilename=ASHER-{#CandidateVersion}-Setup
SetupIconFile=..\assets\asher.ico
UninstallDisplayIcon={app}\ASHER.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
Uninstallable=yes

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "..\artifacts\release\ASHER\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\ASHER"; Filename: "{app}\ASHER.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\ASHER"; Filename: "{app}\ASHER.exe"; WorkingDir: "{app}"; Tasks: desktopicon

; No service, autorun, custom registry, or uninstall process hooks are installed.
; Inno Setup owns and removes its standard Add/Remove Programs entry.
; ASHER user data under %APPDATA%\ASHER is intentionally preserved on uninstall.
