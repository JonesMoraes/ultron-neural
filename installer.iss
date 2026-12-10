; Inno Setup Script para ULTRON Neural (Instalador de 1 Clique)
; Desenvolvido para máxima simplicidade do usuário final (sem necessidade de privilégios de Administrador)

#define MyAppName "ULTRON Neural"
#ifndef MyAppVersion
  #define MyAppVersion "2.8.1"
#endif
#define MyAppPublisher "Jones Moraes"
#define MyAppURL "https://github.com/JonesMoraes/ultron-neural"
#define MyAppExeName "ULTRON.exe"
#ifndef SourceDir
  #define SourceDir "..\executavel"
#endif
#ifndef OutputDirPath
  #define OutputDirPath "..\executavel"
#endif
#ifndef OutputFileName
  #define OutputFileName "Instalar_ULTRON_v2.8.1_final"
#endif

[Setup]
AppId={{D8E5F921-9988-4F8A-A4E2-8BCDE1234567}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
DefaultDirName={localappdata}\Programs\EloNeural
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDirPath}
OutputBaseFilename={#OutputFileName}
SetupIconFile={#SourceDir}\ultron.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
WizardImageFile=Assets\wizard.bmp,Assets\wizard-2x.bmp
WizardSmallImageFile=Assets\wizard-small.bmp,Assets\wizard-small-2x.bmp
DisableWelcomePage=no
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayIcon={app}\ultron.ico
UninstallDisplayName={#MyAppName} versão {#MyAppVersion}
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Messages]
ConfirmUninstall=Deseja desinstalar o ULTRON Neural?

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#SourceDir}\{#MyAppExeName}"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\ultron.ico"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\MANUAL_DO_USUARIO_ELO.pdf"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\LEIA-ME_PRIMEIROS_PASSOS.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#SourceDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\ultron.ico"
Name: "{autoprograms}\{#MyAppName}\Desinstalar o {#MyAppName}"; Filename: "{uninstallexe}"; IconFilename: "{app}\ultron.ico"
Name: "{autoprograms}\{#MyAppName}\Manual do Usuário"; Filename: "{app}\MANUAL_DO_USUARIO_ELO.pdf"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\ultron.ico"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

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
  UserDataDir: String;
begin
  DetectedPrevVersion := Trim(QueryPrevRegistryString('DisplayVersion'));
  DetectedUninstallCmd := Trim(QueryPrevRegistryString('UninstallString'));
  DetectedInstallDir := Trim(QueryPrevRegistryString('InstallLocation'));

  DefaultAppDir := ExpandConstant('{localappdata}\Programs\EloNeural');
  UserDataDir := ExpandConstant('{localappdata}\EloCommercial');

  Result :=
    (DetectedPrevVersion <> '') or
    (DetectedUninstallCmd <> '') or
    DirExists(DefaultAppDir) or
    DirExists(UserDataDir);
end;

procedure TerminateRunningEloProcesses();
var
  ResultCode: Integer;
  PsCmd: String;
begin
  Exec('taskkill.exe', '/F /IM Elo.exe /T', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  PsCmd := '-NoProfile -ExecutionPolicy Bypass -Command "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like ''*EloCommercial*app_profile*'' -or $_.Name -eq ''Elo.exe'' } | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }"';
  Exec('powershell.exe', PsCmd, '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Sleep(350);
end;

procedure PerformCleanPreviousRemoval();
var
  UninstallExe: String;
  ResultCode: Integer;
  DefaultAppDir: String;
  UserDataDir: String;
begin
  TerminateRunningEloProcesses();

  if DetectedUninstallCmd <> '' then
  begin
    UninstallExe := RemoveQuotes(DetectedUninstallCmd);
    if FileExists(UninstallExe) then
    begin
      Exec(UninstallExe, '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
      Sleep(400);
    end;
  end;

  DefaultAppDir := ExpandConstant('{localappdata}\Programs\EloNeural');
  if (DetectedInstallDir <> '') and DirExists(DetectedInstallDir) then
  begin
    DelTree(DetectedInstallDir, True, True, True);
  end;
  if DirExists(DefaultAppDir) then
  begin
    DelTree(DefaultAppDir, True, True, True);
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
    SummaryText := 'Instalação ou dados anteriores encontrados em {localappdata}\EloCommercial / Programs\EloNeural';

  PromptMsg :=
    'O instalador identificou uma build ou dados anteriores do ULTRON Neural neste computador.' + #13#10 +
    '(' + SummaryText + ')' + #13#10 + #13#10 +
    'Deseja remover a versão anterior e limpar TODOS os dados salvos (incluindo chaves de API em secrets.dpapi, app_profile, memórias e cache) antes de instalar a v{#MyAppVersion}?' + #13#10 + #13#10 +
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
    TerminateRunningEloProcesses();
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
      TerminateRunningEloProcesses();
      DataDir := ExpandConstant('{localappdata}\EloCommercial');
      if DirExists(DataDir) then
      begin
        DelTree(DataDir, True, True, True);
      end;
    end;
  end;
end;
