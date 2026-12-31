; Recipe for the Windows installer. Run it through scripts/build_app.py.
; It installs for the current user only, so no administrator rights are needed.

Unicode true
!include "MUI2.nsh"
!include "LogicLib.nsh"

Name "FileFinder"
OutFile "${OUTPUT}"
RequestExecutionLevel user
SetCompressor /SOLID lzma

; The folder is fixed on purpose. The uninstaller deletes this whole folder, so
; nobody should be able to choose one that also holds their own files.
InstallDir "$LOCALAPPDATA\Programs\FileFinder"

VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "FileFinder"
VIAddVersionKey "FileDescription" "FileFinder installer"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "MIT License"

!define UNINSTALL "Software\Microsoft\Windows\CurrentVersion\Uninstall\FileFinder"
!define WEBVIEW "Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
!define MUI_ICON "icon.ico"
!define MUI_UNICON "icon.ico"
!define MUI_FINISHPAGE_RUN "$INSTDIR\FileFinder.exe"

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "..\LICENSE"
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

; Windows does not let anyone delete a program that is running.
!macro CheckNotRunning un
Function ${un}CheckNotRunning
  ${If} ${FileExists} "$INSTDIR\FileFinder.exe"
    again:
    ClearErrors
    FileOpen $0 "$INSTDIR\FileFinder.exe" a
    ${If} ${Errors}
      MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "FileFinder is open. Close it, then choose Retry." /SD IDCANCEL IDRETRY again
      Abort
    ${EndIf}
    FileClose $0
  ${EndIf}
FunctionEnd
!macroend
!insertmacro CheckNotRunning ""
!insertmacro CheckNotRunning "un."

Function .onInit
  ; Ignore a folder given on the command line, for the reason above.
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\FileFinder"
  ReadRegStr $0 HKLM "SOFTWARE\WOW6432Node\${WEBVIEW}" "pv"
  ${If} $0 == ""
    ReadRegStr $0 HKCU "Software\${WEBVIEW}" "pv"
  ${EndIf}
  ${If} $0 == ""
    MessageBox MB_OK|MB_ICONINFORMATION "FileFinder needs Microsoft Edge WebView2, which most computers already have. If FileFinder does not open, install WebView2 from Microsoft's website." /SD IDOK
  ${EndIf}
FunctionEnd

Function un.onInit
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\FileFinder"
FunctionEnd

Section
  Call CheckNotRunning
  ; Remove the old version first, so no outdated parts stay behind.
  RMDir /r "$INSTDIR"
  SetOutPath "$INSTDIR"
  File /r "${APP}\*.*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\FileFinder.lnk" "$INSTDIR\FileFinder.exe"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayName" "FileFinder"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${UNINSTALL}" "DisplayIcon" "$INSTDIR\FileFinder.exe"
  WriteRegStr HKCU "${UNINSTALL}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${UNINSTALL}" "NoModify" 1
  WriteRegDWORD HKCU "${UNINSTALL}" "NoRepair" 1
SectionEnd

Section "Uninstall"
  Call un.CheckNotRunning
  RMDir /r "$INSTDIR"
  Delete "$SMPROGRAMS\FileFinder.lnk"
  DeleteRegKey HKCU "${UNINSTALL}"
  MessageBox MB_YESNO|MB_ICONQUESTION|MB_DEFBUTTON2 "Also delete FileFinder's search index and settings? Your own files are not touched either way." /SD IDNO IDNO keep
    Delete "$LOCALAPPDATA\FileFinder\index.db"
    Delete "$LOCALAPPDATA\FileFinder\index.db-wal"
    Delete "$LOCALAPPDATA\FileFinder\index.db-shm"
    RMDir "$LOCALAPPDATA\FileFinder"
  keep:
SectionEnd
