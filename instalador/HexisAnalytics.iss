; Instalador do Hexis Analytics (Inno Setup 6).
;
; Gerado por:  py empacotar_analytics.py
; que monta antes a MESMA pasta portatil provada do Forensics
; (dist\HexisForensics-portatil) -- interpretador assinado + core + o pacote
; analytics -- e a verifica executando a suite e abrindo as duas janelas.
;
; O Hexis Analytics e a bancada de indexacao/analise: LE as aquisicoes ja
; seladas sem toca-las. Instala por usuario, sem Administrador. Os casos ficam
; na mesma pasta da suite (%USERPROFILE%\HexisForensics-Casos), e a
; desinstalacao nao toca neles.
;
; A identidade visual e a MESMA do Forensics: o icone e o hexagono da marca
; (assets\marca\icone.ico), identico nos dois programas.

#ifndef Versao
  #define Versao "0.1.0"
#endif

#define Nome "Hexis Analytics"
#define Portatil "..\dist\HexisForensics-portatil"

[Setup]
AppId={{B2B7F3B4-6B9C-4D2E-A1F7-2C9E5D8A4F10}
AppName={#Nome}
AppVersion={#Versao}
AppVerName={#Nome} {#Versao}
AppPublisher=Hexis Forensics
DefaultDirName={localappdata}\Programs\HexisAnalytics
DefaultGroupName={#Nome}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=HexisAnalytics-Setup-{#Versao}
SetupIconFile=..\assets\marca\icone.ico
UninstallDisplayIcon={app}\assets\marca\icone.ico
UninstallDisplayName={#Nome} {#Versao}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
LicenseFile=TERMOS_DE_USO.txt
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "ptbr"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "atalhodesktop"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Dirs]
Name: "{%USERPROFILE}\HexisForensics-Casos"

[Files]
; Mesmo bundle do Forensics (interpretador + core + analytics). As extracoes de
; quem empacotou nunca viajam, e APK posto em binario\ tambem nao.
Source: "{#Portatil}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; Excludes: "\extracoes\*,\binario\*.apk,__pycache__,*.pyc"
Source: "instalada.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#Nome}"; Filename: "{app}\python\pythonw.exe"; Parameters: "-s -E -B ""{app}\main_analytics.py"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\marca\icone.ico"; Comment: "Indexação e análise das aquisições seladas"
Name: "{group}\Pasta de casos"; Filename: "{%USERPROFILE}\HexisForensics-Casos"
Name: "{group}\Desinstalar {#Nome}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#Nome}"; Filename: "{app}\python\pythonw.exe"; Parameters: "-s -E -B ""{app}\main_analytics.py"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\marca\icone.ico"; Tasks: atalhodesktop

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-s -E -B ""{app}\main_analytics.py"""; WorkingDir: "{app}"; Description: "Abrir o {#Nome}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\__pycache__"
Type: filesandordirs; Name: "{app}\core\__pycache__"
Type: filesandordirs; Name: "{app}\services\__pycache__"
Type: filesandordirs; Name: "{app}\ui\__pycache__"
Type: filesandordirs; Name: "{app}\analytics\__pycache__"
