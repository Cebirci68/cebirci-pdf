#ifndef SourceDir
  #define SourceDir "build\stage"
#endif
#ifndef OutputDir
  #define OutputDir "build\out"
#endif
#ifndef IconPath
  #define IconPath "..\assets\cebirci-pdf.ico"
#endif
#ifndef LangFile
  #define LangFile "compiler:Default.isl"
#endif
#ifndef AppVersion
  #define AppVersion "1.2.0"
#endif

[Setup]
AppId={{8F6C4B9E-7C1D-4D5A-9B3C-CEB1RC1PDF01}
AppName=Cebirci PDF
AppVersion={#AppVersion}
AppVerName=Cebirci PDF {#AppVersion}
AppPublisher=Cebirci
DefaultDirName={autopf}\Cebirci PDF
DefaultGroupName=Cebirci PDF
AllowNoIcons=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=Cebirci-PDF-Setup
SetupIconFile={#IconPath}
UninstallDisplayIcon={app}\assets\cebirci-pdf.ico
ChangesAssociations=yes
Compression=lzma2/fast
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes

[Languages]
Name: "tr"; MessagesFile: "{#LangFile}"

[Tasks]
Name: "desktopicon"; Description: "Masaüstünde kısayol oluştur"; GroupDescription: "Ek görevler:"
Name: "pdfassoc"; Description: "PDF dosyaları için 'Birlikte Aç' menüsüne ekle"; GroupDescription: "Ek görevler:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Cebirci PDF"; Filename: "{app}\CebirciPDF.exe"; WorkingDir: "{app}"; IconFilename: "{app}\assets\cebirci-pdf.ico"
Name: "{group}\Cebirci PDF'yi Kaldır"; Filename: "{uninstallexe}"
Name: "{autodesktop}\Cebirci PDF"; Filename: "{app}\CebirciPDF.exe"; WorkingDir: "{app}"; IconFilename: "{app}\assets\cebirci-pdf.ico"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Classes\CebirciPDF.Document"; ValueType: string; ValueName: ""; ValueData: "PDF Belgesi (Cebirci PDF)"; Flags: uninsdeletekey; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Classes\CebirciPDF.Document\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\assets\cebirci-pdf-doc.ico,0"; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Classes\CebirciPDF.Document\Application"; ValueType: string; ValueName: "ApplicationName"; ValueData: "Cebirci PDF"; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Classes\CebirciPDF.Document\Application"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Hızlı, sade PDF görüntüleyici ve düzenleyici"; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Classes\CebirciPDF.Document\Application"; ValueType: string; ValueName: "ApplicationIcon"; ValueData: "{app}\assets\cebirci-pdf.ico,0"; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Classes\CebirciPDF.Document\shell\open"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "Cebirci PDF"; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Classes\CebirciPDF.Document\shell\open"; ValueType: string; ValueName: "Icon"; ValueData: "{app}\assets\cebirci-pdf.ico,0"; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Classes\CebirciPDF.Document\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\CebirciPDF.exe"" ""%1"""; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Classes\.pdf\OpenWithProgids"; ValueType: string; ValueName: "CebirciPDF.Document"; ValueData: ""; Flags: uninsdeletevalue; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Classes\Applications\CebirciPDF.exe"; ValueType: string; ValueName: "FriendlyAppName"; ValueData: "Cebirci PDF"; Flags: uninsdeletekey; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Classes\Applications\CebirciPDF.exe\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\assets\cebirci-pdf.ico,0"; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Classes\Applications\CebirciPDF.exe\SupportedTypes"; ValueType: string; ValueName: ".pdf"; ValueData: ""; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Classes\Applications\CebirciPDF.exe\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\CebirciPDF.exe"" ""%1"""; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Cebirci\CebirciPDF\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "Cebirci PDF"; Flags: uninsdeletekey; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Cebirci\CebirciPDF\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Hızlı, sade PDF görüntüleyici ve düzenleyici"; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\Cebirci\CebirciPDF\Capabilities\FileAssociations"; ValueType: string; ValueName: ".pdf"; ValueData: "CebirciPDF.Document"; Tasks: pdfassoc
Root: HKCU; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "Cebirci PDF"; ValueData: "Software\Cebirci\CebirciPDF\Capabilities"; Flags: uninsdeletevalue; Tasks: pdfassoc

[Run]
Filename: "{app}\CebirciPDF.exe"; Description: "Cebirci PDF'yi şimdi başlat"; Flags: nowait postinstall skipifsilent
