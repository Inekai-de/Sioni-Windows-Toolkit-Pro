; Compiler contract: Inno Setup 7 only (32- or 64-bit compiler).
#if (Ver < 0x07000000) || (Ver >= 0x08000000)
  #error This installer requires Inno Setup 7.
#endif

#define MyAppName "Sioni Windows Toolkit Pro"
#define MyAppVersion "3.1.1"
#define MyAppDisplayVersion "3.1.1"
#define MyAppPublisher "Sioni"
#define MyAppExeName "Sioni Windows Toolkit Pro.exe"

[Setup]
AppId={{8FD7298C-68C6-52C8-A273-80A88F2B43F0}
AppName={#MyAppName}
AppVersion={#MyAppDisplayVersion}
AppVerName={#MyAppName} {#MyAppDisplayVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL=https://sioni.de
AppSupportURL=https://sioni.de
AppUpdatesURL=https://github.com/Inekai-de/Sioni-Windows-Toolkit-Pro/releases/latest
VersionInfoVersion=3.1.1.0
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion=3.1.1.0
VersionInfoProductTextVersion=3.1.1
VersionInfoCompany={#MyAppPublisher}
DefaultDirName={autopf}\Sioni Windows Toolkit Pro
DefaultGroupName=Sioni Windows Toolkit Pro
DisableProgramGroupPage=yes
AllowNoIcons=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist_installer
OutputBaseFilename=Sioni_Windows_Toolkit_Pro_3.1.1_Setup_Windows_x64
SetupIconFile=..\app\assets\app_icon.ico
WizardImageFile=assets\Sioni_Wizard_Logo.png
WizardSmallImageFile=..\app\assets\app_icon.png
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern dark includetitlebar hidebevels
WizardBackColor=#20242b
WizardImageBackColor=#20242b
WizardSmallImageBackColor=#20242b
DisableWelcomePage=no
SetupMutex=Sioni.Windows.Toolkit.Pro.Setup
SetupLogging=yes
CloseApplications=yes
RestartApplications=no
UsePreviousAppDir=yes
ShowLanguageDialog=yes
UsePreviousLanguage=yes
UsePreviousTasks=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "pt"; MessagesFile: "compiler:Languages\Portuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\dist_onedir\Sioni Windows Toolkit Pro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Sioni Windows Toolkit Pro"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--initial-language={language}"; WorkingDir: "{app}"
Name: "{autodesktop}\Sioni Windows Toolkit Pro"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--initial-language={language}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\RELEASE_NOTES.txt"; Description: "{cm:SioniShowChanges}"; Flags: shellexec postinstall skipifsilent unchecked
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Parameters: "--initial-language={language}"; WorkingDir: "{app}"; Flags: shellexec nowait postinstall skipifsilent
Filename: "{app}\{#MyAppExeName}"; Parameters: "--initial-language={language}"; WorkingDir: "{app}"; Check: IsToolkitUpdate; Flags: shellexec nowait runasoriginaluser skipifnotsilent

[Messages]
de.WelcomeLabel1=Willkommen bei Sioni Windows Toolkit Pro
de.FinishedHeadingLabel=Sioni Windows Toolkit Pro ist bereit
de.FinishedLabel=Die Installation ist abgeschlossen. Du kannst die Anwendung jetzt starten.
de.BeveledLabel=Sioni | sioni.de
en.WelcomeLabel1=Welcome to Sioni Windows Toolkit Pro
en.FinishedHeadingLabel=Sioni Windows Toolkit Pro is ready
en.FinishedLabel=Installation is complete. You can now start the application.
en.BeveledLabel=Sioni | sioni.de
fr.WelcomeLabel1=Bienvenue dans Sioni Windows Toolkit Pro
fr.FinishedHeadingLabel=Sioni Windows Toolkit Pro est prêt
fr.FinishedLabel=L’installation est terminée. Vous pouvez démarrer l’application.
fr.BeveledLabel=Sioni | sioni.de
es.WelcomeLabel1=Bienvenido a Sioni Windows Toolkit Pro
es.FinishedHeadingLabel=Sioni Windows Toolkit Pro está listo
es.FinishedLabel=La instalación ha terminado. Ya puedes iniciar la aplicación.
es.BeveledLabel=Sioni | sioni.de
it.WelcomeLabel1=Benvenuto in Sioni Windows Toolkit Pro
it.FinishedHeadingLabel=Sioni Windows Toolkit Pro è pronto
it.FinishedLabel=L’installazione è completata. Ora puoi avviare l’applicazione.
it.BeveledLabel=Sioni | sioni.de
pt.WelcomeLabel1=Bem-vindo ao Sioni Windows Toolkit Pro
pt.FinishedHeadingLabel=Sioni Windows Toolkit Pro está pronto
pt.FinishedLabel=A instalação está concluída. Pode iniciar a aplicação.
pt.BeveledLabel=Sioni | sioni.de

[CustomMessages]
de.SioniClosing=Windows Toolkit Pro wird beendet
de.SioniWait=Das Setup wartet, bis Windows die bisherigen Toolkit-Prozesse beendet hat.
de.SioniStillOpen=Der Toolkit-Prozess mit der PID %1 läuft noch. Schließe offene Toolkit-Dialoge oder lass die laufende Arbeit fertig werden.
en.SioniClosing=Closing Windows Toolkit Pro
en.SioniWait=Setup is waiting for the previous Toolkit processes to exit.
en.SioniStillOpen=Toolkit process %1 is still running. Close open Toolkit dialogs or allow active work to finish.
fr.SioniClosing=Fermeture de Windows Toolkit Pro
fr.SioniWait=Le programme attend la fin des processus Toolkit précédents.
fr.SioniStillOpen=Le processus Toolkit %1 est encore actif. Fermez les boîtes de dialogue ou attendez la fin des tâches.
es.SioniClosing=Cerrando Windows Toolkit Pro
es.SioniWait=El instalador espera a que terminen los procesos anteriores del Toolkit.
es.SioniStillOpen=El proceso %1 del Toolkit sigue activo. Cierre sus diálogos o espere a que terminen las tareas.
it.SioniClosing=Chiusura di Windows Toolkit Pro
it.SioniWait=Il programma attende la chiusura dei processi precedenti del Toolkit.
it.SioniStillOpen=Il processo %1 del Toolkit è ancora attivo. Chiudere le finestre di dialogo o attendere la fine delle attività.
pt.SioniClosing=A fechar o Windows Toolkit Pro
pt.SioniWait=A instalação aguarda o fim dos processos anteriores do Toolkit.
pt.SioniStillOpen=O processo %1 do Toolkit continua ativo. Feche as caixas de diálogo ou aguarde a conclusão das tarefas.
de.SioniIntro=Diagnose, Reparatur und praktische Soforthilfe für Windows. Der Assistent führt dich durch die Installation von Version %1.
de.SioniUpgrade=Vorhandene Version %1 auf %2 aktualisieren. Der bisherige Installationsordner wird übernommen.
de.SioniShowChanges=Neuerungen ansehen
de.SioniInstallVersion=Version %1 installieren
en.SioniIntro=Diagnostics, repairs and practical quick help for Windows. This wizard guides you through installing version %1.
en.SioniUpgrade=Update the existing version %1 to %2. Your previous installation folder is retained.
en.SioniShowChanges=View what’s new
en.SioniInstallVersion=Install version %1
fr.SioniIntro=Diagnostic, réparation et aide rapide pour Windows. Cet assistant vous guide dans l’installation de la version %1.
fr.SioniUpgrade=Mettre à jour la version %1 vers %2. Le dossier d’installation existant est conservé.
fr.SioniShowChanges=Voir les nouveautés
fr.SioniInstallVersion=Installer la version %1
es.SioniIntro=Diagnóstico, reparación y ayuda rápida para Windows. El asistente te guía en la instalación de la versión %1.
es.SioniUpgrade=Actualizar la versión %1 a %2. Se mantiene la carpeta de instalación anterior.
es.SioniShowChanges=Ver novedades
es.SioniInstallVersion=Instalar versión %1
it.SioniIntro=Diagnostica, riparazione e assistenza rapida per Windows. La procedura guidata ti accompagna nell’installazione della versione %1.
it.SioniUpgrade=Aggiorna la versione %1 alla %2. La cartella di installazione precedente viene mantenuta.
it.SioniShowChanges=Visualizza novità
it.SioniInstallVersion=Installa versione %1
pt.SioniIntro=Diagnóstico, reparação e ajuda rápida para Windows. O assistente guia a instalação da versão %1.
pt.SioniUpgrade=Atualizar a versão %1 para %2. A pasta de instalação anterior é mantida.
pt.SioniShowChanges=Ver novidades
pt.SioniInstallVersion=Instalar versão %1

[Code]
var
  SioniPreviousVersion: String;

type
  TProcessIds = array of Cardinal;
  TToolkitProcess = record
    Pid: Cardinal;
    Handle: THandle;
    ClosePosted: Boolean;
  end;
  TToolkitProcesses = array of TToolkitProcess;

function ReadProcessIds(Ids: TProcessIds; Capacity: Cardinal; var Used: Cardinal): Integer;
  external 'K32EnumProcesses@kernel32.dll stdcall';
function OpenToolkitProcess(Access: Cardinal; Inherit: Integer; Pid: Cardinal): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function ProcessImage(Handle: THandle; Flags: Cardinal; Buffer: String; var Count: Cardinal): Integer;
  external 'QueryFullProcessImageNameW@kernel32.dll stdcall';
function WaitForExit(Handle: THandle; Milliseconds: Cardinal): Cardinal;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function ReleaseHandle(Handle: THandle): Integer;
  external 'CloseHandle@kernel32.dll stdcall';
function WalkWindows(Callback: NativeInt; Data: LPARAM): Integer;
  external 'EnumWindows@user32.dll stdcall';
function WindowProcess(Window: HWND; var Pid: Cardinal): Cardinal;
  external 'GetWindowThreadProcessId@user32.dll stdcall';
function WindowOwner(Window: HWND; Command: Cardinal): HWND;
  external 'GetWindow@user32.dll stdcall';
function WindowCaption(Window: HWND; Buffer: String; Count: Integer): Integer;
  external 'GetWindowTextW@user32.dll stdcall';
function Ticks64: Int64;
  external 'GetTickCount64@kernel32.dll stdcall';

var
  ShutdownPage: TOutputMarqueeProgressWizardPage;
  WindowCallback: NativeInt;
  SentClose: Boolean;

function MatchingImage(Handle: THandle; const Target: String): Boolean;
var
  Image: String;
  Count: Cardinal;
begin
  Count := 512;
  SetLength(Image, Count);
  if ProcessImage(Handle, 0, Image, Count) = 0 then begin
    Result := False;
    if DLLGetLastError <> 122 then Exit;
    Count := 32768;
    SetLength(Image, Count);
    if ProcessImage(Handle, 0, Image, Count) = 0 then Exit;
  end;
  SetLength(Image, Count);
  Result := CompareText(Image, Target) = 0;
end;

procedure FindToolkitProcesses(const Target: String; var Found: TToolkitProcesses);
var
  Ids: TProcessIds;
  Used, Capacity: Cardinal;
  I, N: Integer;
  Handle: THandle;
begin
  Used := 0;
  Capacity := 256;
  repeat
    Capacity := Capacity * 2;
    SetArrayLength(Ids, Capacity);
    if ReadProcessIds(Ids, Capacity * 4, Used) = 0 then
      RaiseException(Format('EnumProcesses: %d', [DLLGetLastError]));
  until Used < Capacity * 4;
  for I := 0 to (Integer(Used) div 4) - 1 do begin
    { SYNCHRONIZE and PROCESS_QUERY_LIMITED_INFORMATION, no termination rights. }
    Handle := OpenToolkitProcess($00101000, 0, Ids[I]);
    if Handle <> 0 then begin
      try
        if MatchingImage(Handle, Target) then begin
          N := GetArrayLength(Found);
          SetArrayLength(Found, N + 1);
          Found[N].Pid := Ids[I];
          Found[N].Handle := Handle;
          Found[N].ClosePosted := False;
          Handle := 0;
          Log(Format('Toolkit update: waiting for PID %d (%s)', [Ids[I], Target]));
        end;
      finally
        if Handle <> 0 then ReleaseHandle(Handle);
      end;
    end;
  end;
end;

function CloseToolkitWindow(Window: HWND; ExpectedPid: LPARAM): Integer;
var
  Pid: Cardinal;
  Title: String;
  Count: Integer;
begin
  Result := 1;
  WindowProcess(Window, Pid);
  if Pid <> Cardinal(ExpectedPid) then Exit;
  if WindowOwner(Window, 4) <> 0 then Exit; { GW_OWNER: leave owned dialogs to the host. }
  SetLength(Title, 256);
  Count := WindowCaption(Window, Title, Length(Title));
  SetLength(Title, Count);
  if (Pos('{#MyAppName}', Title) = 1) and PostMessage(Window, $0010, 0, 0) then begin
    SentClose := True;
    Result := 0;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Found: TToolkitProcesses;
  Target: String;
  Deadline, NextRequest: Int64;
  I: Integer;
  Pending, TryClose, PageVisible: Boolean;
  Status: Cardinal;
begin
  Result := '';
  Target := ExpandConstant('{app}\{#MyAppExeName}');
  if not FileExists(Target) then Exit;
  Deadline := Ticks64 + 45000;
  NextRequest := 0;
  PageVisible := False;
  try
    try
      repeat
        SetArrayLength(Found, 0);
        try
          FindToolkitProcesses(Target, Found);
          if GetArrayLength(Found) = 0 then Exit;
          if not PageVisible then begin
            ShutdownPage.Show;
            PageVisible := True;
          end;
          repeat
            Pending := False;
            TryClose := Ticks64 >= NextRequest;
            for I := 0 to GetArrayLength(Found) - 1 do begin
              Status := WaitForExit(Found[I].Handle, 0);
              if Status = $FFFFFFFF then RaiseException(Format('Windows: %d', [DLLGetLastError]));
              if Status <> 0 then begin
                Pending := True;
                if Ticks64 >= Deadline then begin
                  Result := FmtMessage(CustomMessage('SioniStillOpen'), [IntToStr(Found[I].Pid)]);
                  Log(Result);
                  Exit;
                end;
                if TryClose and not Found[I].ClosePosted then begin
                  SentClose := False;
                  WalkWindows(WindowCallback, Found[I].Pid);
                  Found[I].ClosePosted := SentClose;
                end;
              end;
            end;
            if TryClose then NextRequest := Ticks64 + 500;
            if Pending then begin
              ShutdownPage.Animate;
              Sleep(75);
            end;
          until not Pending;
        finally
          for I := 0 to GetArrayLength(Found) - 1 do ReleaseHandle(Found[I].Handle);
        end;
        { Catch an instance launched while an earlier one was shutting down. }
      until False;
    except
      Result := GetExceptionMessage;
      Log(Result);
    end;
  finally
    if PageVisible then ShutdownPage.Hide;
  end;
end;

function IsToolkitUpdate: Boolean;
begin
  Result := ExpandConstant('{param:SWTUPDATE|0}') = '1';
end;

procedure InitializeWizard();
var
  UninstallKey: String;
begin
  WindowCallback := CreateCallback(@CloseToolkitWindow);
  ShutdownPage := CreateOutputMarqueeProgressPage(CustomMessage('SioniClosing'), CustomMessage('SioniWait'));
  UninstallKey := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{8FD7298C-68C6-52C8-A273-80A88F2B43F0}_is1';
  SioniPreviousVersion := '';
  if not RegQueryStringValue(HKLM64, UninstallKey, 'DisplayVersion', SioniPreviousVersion) then
    RegQueryStringValue(HKCU64, UninstallKey, 'DisplayVersion', SioniPreviousVersion);
  if SioniPreviousVersion <> '' then
    WizardForm.WelcomeLabel2.Caption := FmtMessage(CustomMessage('SioniUpgrade'), [SioniPreviousVersion, '{#MyAppDisplayVersion}'])
  else
    WizardForm.WelcomeLabel2.Caption := FmtMessage(CustomMessage('SioniIntro'), ['{#MyAppDisplayVersion}']);
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  if SioniPreviousVersion <> '' then
    Result := FmtMessage(CustomMessage('SioniUpgrade'), [SioniPreviousVersion, '{#MyAppDisplayVersion}'])
  else
    Result := FmtMessage(CustomMessage('SioniInstallVersion'), ['{#MyAppDisplayVersion}']);
  Result := Result + NewLine + NewLine + MemoDirInfo;
  if MemoGroupInfo <> '' then Result := Result + NewLine + NewLine + MemoGroupInfo;
  if MemoTasksInfo <> '' then Result := Result + NewLine + NewLine + MemoTasksInfo;
end;
