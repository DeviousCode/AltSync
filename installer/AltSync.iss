#define MyAppName "AltSync"
#define MyAppVersion "0.7.4"
#ifndef MyAppId
#define MyAppId "SushiCode.AltSync"
#endif
[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=SushiCode
VersionInfoCompany=SushiCode
VersionInfoDescription=AltSync Windows companion installer
VersionInfoVersion={#MyAppVersion}.0
LicenseFile=..\LICENSE
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DefaultDirName={localappdata}\Programs\SushiCode\AltSync
DefaultGroupName=AltSync
DisableDirPage=no
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=AltSync_Setup
SetupIconFile=..\altsync.ico
UninstallDisplayIcon={app}\AltSync.exe
UninstallDisplayName=AltSync
Uninstallable=yes
CreateUninstallRegKey=yes
Compression=lzma2
SolidCompression=yes
WizardStyle=modern dark polar includetitlebar hidebevels
WizardBackColor=#101225
WizardBackImageFile=assets\wizard-background.png
WizardImageFile=assets\wizard-sidebar.png
WizardSmallImageFile=assets\wizard-logo.png
WizardImageBackColor=#101225
WizardSmallImageBackColor=#101225
DisableWelcomePage=no
CloseApplications=no
RestartApplications=no
AppMutex=Local\SushiCode.AltSync.Companion
[Messages]
WelcomeLabel1=Welcome to AltSync
WelcomeLabel2=Your character. Your Discord identity.%n%nSetup will install AltSync and its bundled WoW addon files on your computer.%n%nAfter installation, AltSync will guide you through connecting Discord, enabling your servers, and choosing your game.
FinishedHeadingLabel=AltSync is ready
FinishedLabel=AltSync has been installed.%n%nOpen the app to connect Discord and complete the setup guide. Your nickname will follow the character you play in your enabled servers while you are in voice.
[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked
[Files]
Source: "..\dist\AltSync\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_LICENSES\*"; DestDir: "{app}\licenses"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\AltSync"; Filename: "{app}\AltSync.exe"
Name: "{group}\Uninstall AltSync"; Filename: "{uninstallexe}"
Name: "{userdesktop}\AltSync"; Filename: "{app}\AltSync.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\AltSync.exe"; Description: "Launch AltSync"; Flags: nowait postinstall skipifsilent
[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  Value, Expected: String;
begin
  if CurUninstallStep = usUninstall then begin
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'SushiCodeAltSync', Value) then begin
      Expected := Lowercase('"' + ExpandConstant('{app}\AltSync.exe') + '"');
      Value := Lowercase(Value);
      if (Value = Expected) or (Pos(Expected + ' ', Value) = 1) then
        RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'SushiCodeAltSync');
    end;
  end;
end;
