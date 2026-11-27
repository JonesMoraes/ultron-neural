[Setup]
AppName=ULTRON Desktop
AppVersion=1.0.0
DefaultDirName={autopf}\ULTRON Desktop
DefaultGroupName=ULTRON
OutputDir=.
OutputBaseFilename=UltronInstallPackage
Compression=lzma
SolidCompression=yes

[Files]
Source: "C:\Users\Windows 11 MF\AppData\Local\Programs\UltronNeural\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
