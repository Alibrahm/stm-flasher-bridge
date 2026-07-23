; MyAppVersion is passed at build time: ISCC.exe /DMyAppVersion=1.6.0 stmcompiler.iss
; (see .github/workflows/build.yml, sourced from the VERSION file at repo root).
; Falls back to 0.0.0-dev for ad-hoc local builds that don't pass /D.
#ifndef MyAppVersion
  #define MyAppVersion "0.0.0-dev"
#endif

[Setup]
AppName=STM Flasher Bridge
AppVersion={#MyAppVersion}
DefaultDirName={localappdata}\STMFlasher
DefaultGroupName=STM Flasher
OutputDir=.
OutputBaseFilename=STMFlasher_Installer
PrivilegesRequired=admin

[Files]
Source: "stm32_flasher.exe"; DestDir: "{localappdata}\STMFlasher"; Flags: overwritereadonly uninsneveruninstall
Source: "com0com\*"; DestDir: "{localappdata}\STMFlasher\com0com"; Flags: recursesubdirs createallsubdirs overwritereadonly uninsneveruninstall
Source: "Setup_com0com_v2.2.2.0_W7_x64_signed.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall

[Run]
; Dependencies are configured via [Code] section below

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\STMFlasher"

[Registry]
Root: HKCU; Subkey: "Software\Classes\stmflasher"; ValueType: string; ValueName: ""; ValueData: "URL:STM Flasher Protocol"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\stmflasher"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKCU; Subkey: "Software\Classes\stmflasher\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{localappdata}\STMFlasher\stm32_flasher.exe"" ""%1"""
Root: HKCU; Subkey: "Software\Microsoft\Internet Explorer\ProtocolExecute\stmflasher"; ValueType: dword; ValueName: "WarnOnOpen"; ValueData: 0
Root: HKCU; Subkey: "Software\Microsoft\Windows\Shell\Associations\UrlAssociations\stmflasher\UserChoice"; ValueType: string; ValueName: "ProgId"; ValueData: "stmflasher"
Root: HKCU; Subkey: "Software\Policies\Google\Chrome\URLAllowlist"; ValueType: string; ValueName: "1"; ValueData: "stmflasher://*"
Root: HKCU; Subkey: "Software\Policies\Microsoft\Edge\URLAllowlist"; ValueType: string; ValueName: "1"; ValueData: "stmflasher://*"

[Icons]
Name: "{group}\STM Flasher"; Filename: "{localappdata}\STMFlasher\stm32_flasher.exe"

[Code]
var
  Summary: String;
  StepOK: Integer;
  StepTotal: Integer;

procedure LogResult(const Name: String; OK: Boolean);
begin
  if OK then begin
    Summary := Summary + '    [OK]   ' + Name + #13#10;
    StepOK := StepOK + 1;
  end else
    Summary := Summary + '    [FAIL] ' + Name + #13#10;
end;

function FindSetupC: String;
begin
  Result := 'C:\Program Files (x86)\com0com\setupc.exe';
  if not FileExists(Result) then
    Result := ExpandConstant('{localappdata}\STMFlasher\com0com\setupc.exe');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Page: TOutputProgressWizardPage;
  RC: Integer;
  OK: Boolean;
  SC, Inst: String;
begin
  if CurStep <> ssPostInstall then Exit;

  Summary := '';
  StepOK := 0;
  StepTotal := 4;

  Page := CreateOutputProgressPage(
    'Configuring Dependencies',
    'Setting up STM Flasher Bridge components...');
  Page.SetProgress(0, StepTotal);
  Page.Show;
  try
    { Step 1 - Remove old com0com v3.0 if present }
    Page.SetText('Removing old com0com v3.0 (if present)...', '');
    if FileExists('C:\Program Files (x86)\com0com\uninstall.exe') then
      OK := Exec('C:\Program Files (x86)\com0com\uninstall.exe',
                  '/S', '', SW_HIDE, ewWaitUntilTerminated, RC)
    else
      OK := True;
    LogResult('Remove old com0com v3.0', OK);
    Page.SetProgress(1, StepTotal);

    { Step 2 - Install com0com v2.2.2.0 }
    Page.SetText('Installing com0com v2.2.2.0 driver...', '');
    Inst := ExpandConstant('{tmp}\Setup_com0com_v2.2.2.0_W7_x64_signed.exe');
    OK := Exec(Inst, '/S', '', SW_HIDE, ewWaitUntilTerminated, RC);
    LogResult('Install com0com v2.2.2.0 driver', OK);
    Page.SetProgress(2, StepTotal);

    { Step 3 - Create virtual COM ports }
    Page.SetText('Creating virtual COM ports COM88 / COM99...', '');
    SC := FindSetupC;
    Exec(SC, 'remove 0', '', SW_HIDE, ewWaitUntilTerminated, RC);
    Exec(SC, 'remove 1', '', SW_HIDE, ewWaitUntilTerminated, RC);
    OK := Exec(SC, 'install PortName=COM88 PortName=COM99',
               '', SW_HIDE, ewWaitUntilTerminated, RC);
    LogResult('Create COM88 / COM99 virtual ports', OK);
    Page.SetProgress(3, StepTotal);

    { Step 4 - Configure COM port baud rates }
    Page.SetText('Configuring COM port baud rates (115200)...', '');
    OK := Exec('cmd.exe',
      '/C mode COM88: BAUD=115200 PARITY=N DATA=8 STOP=1',
      '', SW_HIDE, ewWaitUntilTerminated, RC);
    if OK then
      OK := Exec('cmd.exe',
        '/C mode COM99: BAUD=115200 PARITY=N DATA=8 STOP=1',
        '', SW_HIDE, ewWaitUntilTerminated, RC);
    LogResult('Configure COM88/COM99 baud rates', OK);
    Page.SetProgress(4, StepTotal);

  finally
    Page.Hide;
  end;

  if StepOK = StepTotal then
    MsgBox('STM Flasher Bridge installed successfully!' + #13#10 + #13#10 +
      Summary + #13#10 +
      '    Protocol stmflasher:// registered.' + #13#10 +
      '    Browser policies applied (Chrome, Edge).',
      mbInformation, MB_OK)
  else
    MsgBox('STM Flasher Bridge installed with warnings:' + #13#10 + #13#10 +
      Summary + #13#10 +
      IntToStr(StepOK) + ' of ' + IntToStr(StepTotal) +
      ' steps succeeded.',
      mbError, MB_OK);
end;

procedure LogUninstallAction(const Msg: string);
var
  LogPath, Line: string;
begin
  LogPath := ExpandConstant('{userdesktop}\STMFlasher_Uninstall_Log.txt');
  Line := Msg + #13#10;
  SaveStringToFile(LogPath, Line, True);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  RC: Integer;
  SC, AppDir: String;
begin
  if CurUninstallStep = usUninstall then begin
    LogUninstallAction('Uninstallation started...');

    { Remove COM port pairs }
    SC := 'C:\Program Files (x86)\com0com\setupc.exe';
    if not FileExists(SC) then
      SC := ExpandConstant('{localappdata}\STMFlasher\com0com\setupc.exe');
    if FileExists(SC) then begin
      Exec(SC, 'remove 0', '', SW_HIDE, ewWaitUntilTerminated, RC);
      Exec(SC, 'remove 1', '', SW_HIDE, ewWaitUntilTerminated, RC);
      LogUninstallAction('Virtual COM ports removed.');
    end;

    { Uninstall com0com driver }
    if FileExists('C:\Program Files (x86)\com0com\uninstall.exe') then begin
      Exec('C:\Program Files (x86)\com0com\uninstall.exe',
           '/S', '', SW_HIDE, ewWaitUntilTerminated, RC);
      LogUninstallAction('com0com driver uninstalled.');
    end;
    Sleep(2000);

    { Force-delete STMFlasher directory (including runtime-created IMEI folders) }
    AppDir := ExpandConstant('{localappdata}\STMFlasher');
    if DirExists(AppDir) then
      DelTree(AppDir, True, True, True);
    LogUninstallAction('STMFlasher directory cleaned.');
  end;

  if CurUninstallStep = usPostUninstall then
    LogUninstallAction('Uninstallation completed.');
end;

procedure DeinitializeUninstall();
begin
  LogUninstallAction('Final cleanup complete. STM Flasher and dependencies removed.');
end;
