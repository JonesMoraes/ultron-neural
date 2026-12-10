#ifndef AppVersion
  #define AppVersion "2.8.1"
#endif
#define RuntimeExcludes "*.bak,*.log,*.dpapi,*.db,*.sqlite,*.sqlite3,*.sqlite-wal,*.sqlite-shm,*.pyc,.env,.env.*,config.local.json,credentials.json,token.json,tokens.json,session.json,.session.json,secrets.json,\__pycache__,\app_profile,\browser_profiles,\.git"
[Setup]
AppId={{D8E5F921-9988-4F8A-A4E2-8BCDE1234567}
AppName=ULTRON Neural
AppVersion={#AppVersion}
AppPublisher=Jones Moraes
SourceDir=..
DefaultDirName={localappdata}\Programs\UltronNeural
UsePreviousAppDir=no
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=ultron.ico
UninstallDisplayIcon={app}\ultron.ico
OutputDir=instaladores
OutputBaseFilename=Instalar_ULTRON_Neural-{#AppVersion}
Compression=lzma2/fast
SolidCompression=no
WizardStyle=modern
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "ULTRON.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "ultron.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "voz_teste.mp3"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "welcome.mp3"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "MANUAL_DO_USUARIO_ULTRON.pdf"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "LEIA-ME_PRIMEIROS_PASSOS.txt"; DestDir: "{app}"; Flags: ignoreversion skipifsourcedoesntexist
Source: "_internal\*"; DestDir: "{app}\_internal"; Excludes: "{#RuntimeExcludes}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "mcp-bundle\*"; DestDir: "{app}\mcp-bundle"; Excludes: "{#RuntimeExcludes}"; Flags: ignoreversion recursesubdirs skipifsourcedoesntexist
Source: "skills\*"; DestDir: "{app}\skills"; Excludes: "{#RuntimeExcludes}"; Flags: ignoreversion recursesubdirs skipifsourcedoesntexist
Source: "packaging\ultron.iss"; DestDir: "{app}\packaging"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\ULTRON Neural\ULTRON Neural"; Filename: "{app}\ULTRON.exe"; IconFilename: "{app}\ultron.ico"
Name: "{autoprograms}\ULTRON Neural\Desinstalar ULTRON Neural"; Filename: "{uninstallexe}"; IconFilename: "{app}\ultron.ico"
Name: "{autodesktop}\ULTRON Neural"; Filename: "{app}\ULTRON.exe"; IconFilename: "{app}\ultron.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\mcp-bundle\python313\python.exe"; Parameters: "-X utf8 ""{app}\mcp-bundle\register_mcps.py"""; StatusMsg: "Registrando os conectores MCP incluídos..."; Flags: runhidden waituntilterminated skipifdoesntexist
Filename: "{app}\ULTRON.exe"; Description: "Abrir ULTRON Neural"; Flags: nowait postinstall skipifsilent
