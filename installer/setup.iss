#ifndef AppVersion
  #define AppVersion "0.6.4"
#endif
#ifndef Payload
  #define Payload "..\payload"
#endif
#define Product "РезняБот"
#define Key "ReznyaBot"
[Setup]
AppId=44hemuz4.ReznyaBot
AppName={#Product}
AppVersion={#AppVersion}
AppPublisher=4hemuz4
AppPublisherURL=https://github.com/44hemuz4/ReznyaBot
AppSupportURL=https://github.com/44hemuz4/ReznyaBot/issues
AppUpdatesURL=https://github.com/44hemuz4/ReznyaBot/releases
DefaultDirName={localappdata}\Programs\ReznyaBot
DefaultGroupName={#Product}
DisableProgramGroupPage=yes
UsePreviousAppDir=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\out
OutputBaseFilename=ReznyaBot_v{#AppVersion}_Setup_x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=yes
LanguageDetectionMethod=none
CloseApplications=yes
RestartApplications=no
UninstallDisplayIcon={app}\clipbot\assets\reznyabot.ico
UninstallDisplayName={#Product}
SetupIconFile={#Payload}\clipbot\assets\reznyabot.ico
[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
russian.DesktopIcon=Создать ярлык на рабочем столе
english.DesktopIcon=Create a desktop shortcut
russian.Launch=Запустить %1
english.Launch=Launch %1
russian.KeepData=При обновлении выберите папку предыдущей установки. Настройки, модели, историю и личные файлы установщик не удаляет.
english.KeepData=When upgrading, select your previous installation directory. Setup does not delete settings, models, history or personal files.
russian.VoteSetup=Скопировать адрес дока StreamVote в буфер обмена
english.VoteSetup=Copy the StreamVote dock URL to the clipboard
russian.VoteHelp=В OBS откройте Доки — Пользовательские доки браузера и вставьте URL. Добавьте overlay.html источником Браузер (локальный файл, 900×700).
english.VoteHelp=In OBS open Docks — Custom Browser Docks and paste the URL. Add overlay.html as a local Browser Source (900×700).

[Tasks]
Name: "desktopicon"; Description: "{cm:DesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#Payload}\START.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\DIAGNOSTICS.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\VERSION"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\README.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\CHANGELOG.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\CONFIG.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\PUBLISHING_SETUP.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#Payload}\clipbot\*"; DestDir: "{app}\clipbot"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Payload}\requirements\*"; DestDir: "{app}\requirements"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#Payload}\scripts\*"; DestDir: "{app}\scripts"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#Product}"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\scripts\launch.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\clipbot\assets\reznyabot.ico"
Name: "{autodesktop}\{#Product}"; Filename: "{sys}\wscript.exe"; Parameters: """{app}\scripts\launch.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\clipbot\assets\reznyabot.ico"; Tasks: desktopicon
Name: "{group}\{cm:UninstallProgram,{#Product}}"; Filename: "{uninstallexe}"

[Run]
Filename: "{sys}\wscript.exe"; Parameters: """{app}\scripts\launch.vbs"""; Description: "{cm:Launch,{#Product}}"; WorkingDir: "{app}"; Flags: postinstall skipifsilent nowait

