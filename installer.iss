#define MyAppName "TASSIAR"
#ifndef MyAppVersion
  #define MyAppVersion "0.2.0"
#endif
[Setup]
AppId={{5C3E47A0-9E2C-4F3B-9D3B-7A2E4C19A8D1}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=TASSIAR
DefaultDirName={autopf}\TASSIAR
DefaultGroupName=TASSIAR
OutputDir=dist
OutputBaseFilename=TASSIAR-Setup-{#MyAppVersion}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayIcon={app}\TASSIAR.exe
DisableProgramGroupPage=yes
[Languages]
Name: "arabic"; MessagesFile: "compiler:Languages\Arabic.isl"
[Tasks]
Name: "desktopicon"; Description: "إنشاء اختصار على سطح المكتب"; GroupDescription: "اختصارات إضافية:"; Flags: unchecked
[Files]
Source: "dist\TASSIAR.exe"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{group}\TASSIAR"; Filename: "{app}\TASSIAR.exe"
Name: "{autodesktop}\TASSIAR"; Filename: "{app}\TASSIAR.exe"; Tasks: desktopicon
[Run]
Filename: "{app}\TASSIAR.exe"; Description: "تشغيل TASSIAR"; Flags: postinstall nowait skipifsilent
