Unicode true
!include MUI2.nsh
!include x64.nsh
!include WinVer.nsh
Name "Retouchinator"
OutFile "${OUT}"
InstallDir "$PROGRAMFILES64\Retouchinator"
InstallDirRegKey HKLM "Software\Retouchinator" "Dir"
RequestExecutionLevel admin
SetCompressor /SOLID lzma
SetCompressorDictSize 64
ManifestDPIAware true
!define MUI_ICON "${ICO}"
!define MUI_UNICON "${ICO}"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION Starten
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${SRC}\LICENSE.txt"
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_COMPONENTS
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "German"
!insertmacro MUI_LANGUAGE "English"
LangString TWin ${LANG_GERMAN} "Retouchinator braucht Windows 10 oder 11 (64 Bit)."
LangString TWin ${LANG_ENGLISH} "Retouchinator needs Windows 10 or 11 (64 bit)."
LangString TOld ${LANG_GERMAN} "Die vorhandene Version konnte nicht entfernt werden. Bitte Retouchinator schließen und erneut versuchen."
LangString TOld ${LANG_ENGLISH} "The existing version could not be removed. Please close Retouchinator and try again."
LangString TMain ${LANG_GERMAN} "Programm (erforderlich)"
LangString TMain ${LANG_ENGLISH} "Program (required)"
LangString TDesk ${LANG_GERMAN} "Verknüpfung auf dem Desktop"
LangString TDesk ${LANG_ENGLISH} "Desktop shortcut"
VIProductVersion "1.0.2.0"
VIAddVersionKey /LANG=${LANG_GERMAN} "ProductName" "Retouchinator"
VIAddVersionKey /LANG=${LANG_GERMAN} "CompanyName" "Sascha Pape"
VIAddVersionKey /LANG=${LANG_GERMAN} "FileDescription" "Retouchinator Setup"
VIAddVersionKey /LANG=${LANG_GERMAN} "FileVersion" "1.0.2"
VIAddVersionKey /LANG=${LANG_GERMAN} "LegalCopyright" "(c) 2026 Sascha Pape, GPL 3"
!define UK "Software\Microsoft\Windows\CurrentVersion\Uninstall\Retouchinator"
Function Starten
  ; ohne Administratorrechte starten
  Exec '"$WINDIR\explorer.exe" "$INSTDIR\Retouchinator.exe"'
FunctionEnd
Function .onInit
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP "$(TWin)" /SD IDOK
    Abort
  ${EndIf}
  SetRegView 64
FunctionEnd
Function un.onInit
  SetRegView 64
FunctionEnd
!macro Entfernen
  ; nur die selbst angelegten Unterordner und Dateien, nie den ganzen gewaehlten Ordner
  RMDir /r "$INSTDIR\lib"
  RMDir /r "$INSTDIR\app"
  RMDir /r "$INSTDIR\models"
!macroend
Section "$(TMain)" S1
  SectionIn RO
  SetShellVarContext all
  ClearErrors
  ${If} ${FileExists} "$INSTDIR\Retouchinator.exe"
    Delete "$INSTDIR\Retouchinator.exe"
    ${If} ${Errors}
      MessageBox MB_ICONSTOP "$(TOld)" /SD IDOK
      Abort
    ${EndIf}
    !insertmacro Entfernen
  ${EndIf}
  SetOutPath "$INSTDIR"
  File /r "${SRC}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortCut "$SMPROGRAMS\Retouchinator.lnk" "$INSTDIR\Retouchinator.exe"
  WriteRegStr HKLM "Software\Retouchinator" "Dir" "$INSTDIR"
  WriteRegStr HKLM "${UK}" "DisplayName" "Retouchinator"
  WriteRegStr HKLM "${UK}" "DisplayVersion" "1.0.2"
  WriteRegStr HKLM "${UK}" "Publisher" "Sascha Pape"
  WriteRegStr HKLM "${UK}" "URLInfoAbout" "https://github.com/NatorWorks/Retouchinator"
  WriteRegStr HKLM "${UK}" "DisplayIcon" "$INSTDIR\Retouchinator.exe"
  WriteRegStr HKLM "${UK}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKLM "${UK}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegStr HKLM "${UK}" "QuietUninstallString" '"$INSTDIR\Uninstall.exe" /S'
  WriteRegDWORD HKLM "${UK}" "NoModify" 1
  WriteRegDWORD HKLM "${UK}" "NoRepair" 1
  WriteRegDWORD HKLM "${UK}" "EstimatedSize" ${KB}
  WriteRegStr HKLM "Software\Classes\.rtn" "" "Retouchinator.Dokument"
  WriteRegStr HKLM "Software\Classes\Retouchinator.Dokument" "" "Retouchinator-Dokument"
  WriteRegStr HKLM "Software\Classes\Retouchinator.Dokument\DefaultIcon" "" "$INSTDIR\Retouchinator.exe,0"
  WriteRegStr HKLM "Software\Classes\Retouchinator.Dokument\shell\open\command" "" '"$INSTDIR\Retouchinator.exe" "%1"'
  WriteRegStr HKLM "Software\Classes\Applications\Retouchinator.exe" "FriendlyAppName" "Retouchinator"
  WriteRegStr HKLM "Software\Classes\Applications\Retouchinator.exe\shell\open\command" "" '"$INSTDIR\Retouchinator.exe" "%1"'
  System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
SectionEnd
Section "$(TDesk)" S2
  SetShellVarContext all
  CreateShortCut "$DESKTOP\Retouchinator.lnk" "$INSTDIR\Retouchinator.exe"
SectionEnd
Section "Uninstall"
  SetShellVarContext all
  ClearErrors
  Delete "$INSTDIR\Retouchinator.exe"
  ${If} ${Errors}
    MessageBox MB_ICONSTOP "$(TOld)" /SD IDOK
    Abort
  ${EndIf}
  !insertmacro Entfernen
  Delete "$INSTDIR\retouchinator-cli.exe"
  Delete "$INSTDIR\*.dll"
  Delete "$INSTDIR\*.pyd"
  Delete "$INSTDIR\python313.zip"
  Delete "$INSTDIR\python313._pth"
  Delete "$INSTDIR\LICENSE.txt"
  Delete "$INSTDIR\PYTHON-LICENSE.txt"
  Delete "$INSTDIR\THIRD_PARTY.txt"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\Retouchinator.lnk"
  Delete "$DESKTOP\Retouchinator.lnk"
  DeleteRegKey HKLM "${UK}"
  DeleteRegKey HKLM "Software\Retouchinator"
  DeleteRegKey HKLM "Software\Classes\.rtn"
  DeleteRegKey HKLM "Software\Classes\Retouchinator.Dokument"
  DeleteRegKey HKLM "Software\Classes\Applications\Retouchinator.exe"
SectionEnd
