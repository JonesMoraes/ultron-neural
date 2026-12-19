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

[Messages]
ConfirmUninstall=Deseja desinstalar o ULTRON Neural?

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

[Code]
var
  CleanUserData: Boolean;
  CleanPreviousApp: Boolean;
  CleanPreviousUserData: Boolean;
  DetectedPrevVersion: String;
  DetectedUninstallCmd: String;
  DetectedInstallDir: String;

function GetUninstallKey(): String;
begin
  Result := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{D8E5F921-9988-4F8A-A4E2-8BCDE1234567}_is1';
end;

function QueryPrevRegistryString(const ValueName: String): String;
var
  SubKey: String;
begin
  Result := '';
  SubKey := GetUninstallKey();
  if not RegQueryStringValue(HKEY_CURRENT_USER, SubKey, ValueName, Result) then
  begin
    RegQueryStringValue(HKEY_LOCAL_MACHINE, SubKey, ValueName, Result);
  end;
end;

function HasPreviousInstallationOrData(): Boolean;
var
  DefaultAppDir: String;
  LegacyAppDir: String;
  UserDataDir: String;
begin
  DetectedPrevVersion := Trim(QueryPrevRegistryString('DisplayVersion'));
  DetectedUninstallCmd := Trim(QueryPrevRegistryString('UninstallString'));
  DetectedInstallDir := Trim(QueryPrevRegistryString('InstallLocation'));

  DefaultAppDir := ExpandConstant('{localappdata}\Programs\UltronNeural');
  LegacyAppDir := ExpandConstant('{localappdata}\Programs\EloNeural');
  UserDataDir := ExpandConstant('{localappdata}\EloCommercial');

  Result :=
    (DetectedPrevVersion <> '') or
    (DetectedUninstallCmd <> '') or
    DirExists(DefaultAppDir) or
    DirExists(LegacyAppDir) or
    DirExists(UserDataDir);
end;

procedure TerminateRunningUltronProcesses();
var
  ResultCode: Integer;
  PsCmd: String;
begin
  Exec('taskkill.exe', '/F /IM ULTRON.exe /T', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec('taskkill.exe', '/F /IM Elo.exe /T', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  PsCmd := '-NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like ''*EloCommercial*app_profile*'' -or $_.Name -eq ''ULTRON.exe'' -or $_.Name -eq ''Elo.exe'' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"';
  Exec('powershell.exe', PsCmd, '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(350);
end;

function IsUnderProgramsDir(const Path: String): Boolean;
begin
  { Protege o DelTree: so apaga pastas dentro de {localappdata}\Programs. }
  Result := Pos(Lowercase(ExpandConstant('{localappdata}\Programs\')), Lowercase(Path)) = 1;
end;

procedure PerformCleanPreviousRemoval();
var
  UninstallExe: String;
  ResultCode: Integer;
  DefaultAppDir: String;
  LegacyAppDir: String;
  UserDataDir: String;
begin
  TerminateRunningUltronProcesses();

  if DetectedUninstallCmd <> '' then
  begin
    UninstallExe := RemoveQuotes(DetectedUninstallCmd);
    if FileExists(UninstallExe) then
    begin
      Exec(UninstallExe, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
      Sleep(400);
    end;
  end;

  DefaultAppDir := ExpandConstant('{localappdata}\Programs\UltronNeural');
  LegacyAppDir := ExpandConstant('{localappdata}\Programs\EloNeural');
  if (DetectedInstallDir <> '') and IsUnderProgramsDir(DetectedInstallDir) and DirExists(DetectedInstallDir) then
  begin
    DelTree(DetectedInstallDir, True, True, True);
  end;
  if DirExists(DefaultAppDir) then
  begin
    DelTree(DefaultAppDir, True, True, True);
  end;
  if DirExists(LegacyAppDir) then
  begin
    DelTree(LegacyAppDir, True, True, True);
  end;

  if CleanPreviousUserData then
  begin
    UserDataDir := ExpandConstant('{localappdata}\EloCommercial');
    if DirExists(UserDataDir) then
    begin
      DelTree(UserDataDir, True, True, True);
    end;
  end;
end;

function InitializeSetup(): Boolean;
var
  SummaryText: String;
  PromptMsg: String;
  Choice: Integer;
begin
  Result := True;
  CleanPreviousApp := False;
  CleanPreviousUserData := False;

  if not HasPreviousInstallationOrData() then
  begin
    Exit;
  end;

  if WizardSilent() then
  begin
    CleanPreviousApp := True;
    CleanPreviousUserData := False;
    Exit;
  end;

  if DetectedPrevVersion <> '' then
    SummaryText := 'Versão anterior detectada: v' + DetectedPrevVersion
  else
    SummaryText := 'Instalação ou dados anteriores encontrados em {localappdata}\EloCommercial / Programs\UltronNeural';

  PromptMsg :=
    'O instalador identificou uma build ou dados anteriores do ULTRON Neural neste computador.' + #13#10 +
    '(' + SummaryText + ')' + #13#10 + #13#10 +
    'Deseja remover a versão anterior e limpar TODOS os dados salvos (incluindo chaves de API em secrets.dpapi, app_profile, memórias e cache) antes de instalar a v{#AppVersion}?' + #13#10 + #13#10 +
    '• Sim: Remoção limpa completa (recomendado ao trocar de build).' + #13#10 +
    '• Não: Atualiza os arquivos mantendo suas chaves e configurações atuais.' + #13#10 +
    '• Cancelar: Sai do instalador sem alterar nada.';

  Choice := SuppressibleMsgBox(PromptMsg, mbConfirmation, MB_YESNOCANCEL, IDNO);
  if Choice = IDCANCEL then
  begin
    Result := False;
    Exit;
  end;

  CleanPreviousApp := True;
  CleanPreviousUserData := (Choice = IDYES);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
  begin
    TerminateRunningUltronProcesses();
    if CleanPreviousApp then
    begin
      PerformCleanPreviousRemoval();
    end;
  end;
end;

function InitializeUninstall(): Boolean;
var
  Form: TSetupForm;
  PromptLabel: TLabel;
  SubLabel: TLabel;
  CheckClean: TNewCheckBox;
  BtnOk: TNewButton;
  BtnCancel: TNewButton;
begin
  Result := True;
  CleanUserData := False;

  { Desinstalacao silenciosa (ex.: limpeza de versao anterior): preserva os dados e nao abre dialogo. }
  if UninstallSilent() then
  begin
    Exit;
  end;

  Form := CreateCustomForm(ScaleX(480), ScaleY(220), False, True);
  try
    Form.Caption := 'Desinstalação do ULTRON Neural';

    PromptLabel := TLabel.Create(Form);
    PromptLabel.Parent := Form;
    PromptLabel.Left := ScaleX(24);
    PromptLabel.Top := ScaleY(16);
    PromptLabel.Width := ScaleX(432);
    PromptLabel.Font.Style := [fsBold];
    PromptLabel.Font.Size := 10;
    PromptLabel.Caption := 'Preservação de Dados e Banco de Dados';

    SubLabel := TLabel.Create(Form);
    SubLabel.Parent := Form;
    SubLabel.Left := ScaleX(24);
    SubLabel.Top := ScaleY(40);
    SubLabel.Width := ScaleX(432);
    SubLabel.Height := ScaleY(52);
    SubLabel.AutoSize := False;
    SubLabel.WordWrap := True;
    SubLabel.Caption := 'O ULTRON Neural será desinstalado deste computador.' + #13#10 +
      'Por padrão, todos os seus agendamentos da Agenda, listas de tarefas, memórias e chaves de API serão PRESERVADOS para futuras instalações.';

    CheckClean := TNewCheckBox.Create(Form);
    CheckClean.Parent := Form;
    CheckClean.Left := ScaleX(24);
    CheckClean.Top := ScaleY(100);
    CheckClean.Width := ScaleX(432);
    CheckClean.Height := ScaleY(32);
    CheckClean.Caption := 'Apagar definitivamente o banco de dados pessoal (agenda, listas, memórias e chaves)';
    CheckClean.Checked := False;

    BtnOk := TNewButton.Create(Form);
    BtnOk.Parent := Form;
    BtnOk.Left := ScaleX(260);
    BtnOk.Top := ScaleY(148);
    BtnOk.Width := ScaleX(95);
    BtnOk.Height := ScaleY(30);
    BtnOk.Caption := 'Desinstalar';
    BtnOk.ModalResult := mrOk;
    BtnOk.Default := True;

    BtnCancel := TNewButton.Create(Form);
    BtnCancel.Parent := Form;
    BtnCancel.Left := ScaleX(365);
    BtnCancel.Top := ScaleY(148);
    BtnCancel.Width := ScaleX(95);
    BtnCancel.Height := ScaleY(30);
    BtnCancel.Caption := 'Cancelar';
    BtnCancel.ModalResult := mrCancel;

    if Form.ShowModal = mrOk then
    begin
      if CheckClean.Checked then
      begin
        if SuppressibleMsgBox(
          'ATENÇÃO: Você marcou para apagar todos os dados pessoais.' + #13#10 + #13#10 +
          'Isso excluirá permanentemente seu banco de dados de agendamentos na Agenda, listas de tarefas, memórias e chaves de API.' + #13#10 + #13#10 +
          'Tem certeza absoluta de que deseja apagar permanentemente esses dados?',
          mbConfirmation, MB_YESNO, IDNO) <> IDYES then
        begin
          CheckClean.Checked := False;
        end;
      end;
      CleanUserData := CheckClean.Checked;
      Result := True;
    end
    else
    begin
      Result := False;
    end;
  finally
    Form.Free;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  DataDir: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    if CleanUserData then
    begin
      TerminateRunningUltronProcesses();
      DataDir := ExpandConstant('{localappdata}\EloCommercial');
      if DirExists(DataDir) then
      begin
        DelTree(DataDir, True, True, True);
      end;
    end;
  end;
end;
