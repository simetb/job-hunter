; Installer for the current user: it does not ask for administrator permissions.
Unicode true
!include "MUI2.nsh"

Name "Job Hunter"
OutFile "${OUTPUT}"
InstallDir "$LOCALAPPDATA\Programs\Job Hunter"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "Job Hunter ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Job Hunter"
VIAddVersionKey "FileDescription" "Job Hunter installer"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" ""

!define REGKEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\JobHunter"
!define MUI_ICON "${TREE}\job-hunter.ico"
!define MUI_UNICON "${TREE}\job-hunter.ico"
!define MUI_WELCOMEPAGE_TEXT "Job Hunter ${VERSION} will be installed for your user, with everything it needs to run.$\r$\n$\r$\nThe first time you open it you can choose the AI you want to use."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Open Job Hunter"
!define MUI_FINISHPAGE_RUN_FUNCTION OpenApp
!define MUI_UNCONFIRMPAGE_TEXT_TOP "Job Hunter will be uninstalled. Your data (profile, CVs, jobs and applications) is kept in $LOCALAPPDATA\JobHunter."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Function OpenApp
    ExecShell "" "$SMPROGRAMS\Job Hunter\Job Hunter.lnk"
FunctionEnd

; The program's files cannot be replaced or deleted while it is open. An installation made before
; the files were renamed still has programa.py (and `programa.py cerrar` is how it closes).
!macro CloseProgram
    IfFileExists "$INSTDIR\launcher.py" 0 legacy
    retry:
    nsExec::Exec '"$INSTDIR\python\python.exe" "$INSTDIR\launcher.py" close'
    Pop $0
    StrCmp $0 "0" legacy
    MessageBox MB_ABORTRETRYIGNORE|MB_ICONEXCLAMATION "Job Hunter could not be closed. If it is open, close it and retry. If it is already closed, skip this step." /SD IDIGNORE IDRETRY retry IDIGNORE closed
    Abort
    legacy:
    IfFileExists "$INSTDIR\programa.py" 0 closed
    legacy_retry:
    nsExec::Exec '"$INSTDIR\python\python.exe" "$INSTDIR\programa.py" cerrar'
    Pop $0
    StrCmp $0 "0" closed
    MessageBox MB_ABORTRETRYIGNORE|MB_ICONEXCLAMATION "Job Hunter could not be closed. If it is open, close it and retry. If it is already closed, skip this step." /SD IDIGNORE IDRETRY legacy_retry IDIGNORE closed
    Abort
    closed:
!macroend

!macro DeleteProgram
    RMDir /r "$INSTDIR\python"
    RMDir /r "$INSTDIR\pango"
    RMDir /r "$INSTDIR\runner"
    RMDir /r "$INSTDIR\backend"
    RMDir /r "$INSTDIR\prompts"
    RMDir /r "$INSTDIR\web"
    RMDir /r "$INSTDIR\__pycache__"
    Delete "$INSTDIR\launcher.py"
    Delete "$INSTDIR\programa.py"
    Delete "$INSTDIR\VERSION"
    Delete "$INSTDIR\README.md"
    Delete "$INSTDIR\job-hunter.ico"
!macroend

Section
    SetShellVarContext current
    !insertmacro CloseProgram
    !insertmacro DeleteProgram
    ; Leftovers of an installation made before the files were renamed.
    Delete "$INSTDIR\desinstalar.exe"
    Delete "$SMPROGRAMS\Job Hunter\Cerrar Job Hunter.lnk"
    SetOutPath "$INSTDIR"
    File /r "${TREE}\*"
    WriteUninstaller "$INSTDIR\uninstall.exe"

    CreateDirectory "$SMPROGRAMS\Job Hunter"
    CreateShortcut "$SMPROGRAMS\Job Hunter\Job Hunter.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\launcher.py" open --desktop' "$INSTDIR\job-hunter.ico"
    CreateShortcut "$SMPROGRAMS\Job Hunter\Close Job Hunter.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\launcher.py" close --desktop' "$INSTDIR\job-hunter.ico"
    CreateShortcut "$DESKTOP\Job Hunter.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\launcher.py" open --desktop' "$INSTDIR\job-hunter.ico"

    ; Identity of the app for Windows notifications (launcher.py uses the same identifier).
    WriteRegStr HKCU "Software\Classes\AppUserModelId\JobHunter.App" "DisplayName" "Job Hunter"
    WriteRegStr HKCU "Software\Classes\AppUserModelId\JobHunter.App" "IconUri" "$INSTDIR\job-hunter.ico"

    WriteRegStr HKCU "${REGKEY}" "DisplayName" "Job Hunter"
    WriteRegStr HKCU "${REGKEY}" "DisplayVersion" "${VERSION}"
    WriteRegStr HKCU "${REGKEY}" "DisplayIcon" "$INSTDIR\job-hunter.ico"
    WriteRegStr HKCU "${REGKEY}" "UninstallString" '"$INSTDIR\uninstall.exe"'
    WriteRegStr HKCU "${REGKEY}" "QuietUninstallString" '"$INSTDIR\uninstall.exe" /S'
    WriteRegDWORD HKCU "${REGKEY}" "EstimatedSize" ${SIZE}
    WriteRegDWORD HKCU "${REGKEY}" "NoModify" 1
    WriteRegDWORD HKCU "${REGKEY}" "NoRepair" 1
SectionEnd

Section "Uninstall"
    SetShellVarContext current
    !insertmacro CloseProgram
    !insertmacro DeleteProgram
    Delete "$INSTDIR\uninstall.exe"
    RMDir "$INSTDIR"
    RMDir /r "$SMPROGRAMS\Job Hunter"
    Delete "$DESKTOP\Job Hunter.lnk"
    DeleteRegKey HKCU "${REGKEY}"
    DeleteRegKey HKCU "Software\Classes\AppUserModelId\JobHunter.App"
SectionEnd
