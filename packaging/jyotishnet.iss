; SPDX-License-Identifier: AGPL-3.0-or-later
; Windows installer for JyotishNet (Inno Setup 6). Built in CI:
;   iscc /DAppVersion=1.0.0 packaging\jyotishnet.iss
; Installs for the current user, so no administrator prompt. Saved charts live in
; %APPDATA%\JyotishNet and are never removed by the uninstaller.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{A4B98C98-1CDF-47A9-9FA5-5C5E381E351D}
AppName=JyotishNet
AppVersion={#AppVersion}
AppVerName=JyotishNet {#AppVersion}
AppPublisher=JyotishNet contributors
AppPublisherURL=https://github.com/VU3RAZ/jyotishnet
AppSupportURL=https://github.com/VU3RAZ/jyotishnet/issues
DefaultDirName={autopf}\JyotishNet
DefaultGroupName=JyotishNet
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
LicenseFile=..\LICENSE
SetupIconFile=jyotishnet.ico
UninstallDisplayIcon={app}\JyotishNet.exe
OutputDir=..\dist
OutputBaseFilename=JyotishNet-{#AppVersion}-setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist\JyotishNet\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\JyotishNet"; Filename: "{app}\JyotishNet.exe"
Name: "{autodesktop}\JyotishNet"; Filename: "{app}\JyotishNet.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\JyotishNet.exe"; Description: "{cm:LaunchProgram,JyotishNet}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Only what the program writes next to itself; the saved charts in %APPDATA% stay.
Type: filesandordirs; Name: "{app}\__pycache__"
