; Instalador para el usuario actual: no pide permisos de administrador.
Unicode true
!include "MUI2.nsh"

Name "Job Hunter"
OutFile "${SALIDA}"
InstallDir "$LOCALAPPDATA\Programs\Job Hunter"
RequestExecutionLevel user
SetCompressor /SOLID lzma
BrandingText "Job Hunter ${VERSION}"
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "Job Hunter"
VIAddVersionKey "FileDescription" "Instalador de Job Hunter"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" ""

!define REGISTRO "Software\Microsoft\Windows\CurrentVersion\Uninstall\JobHunter"
!define MUI_ICON "${ARBOL}\job-hunter.ico"
!define MUI_UNICON "${ARBOL}\job-hunter.ico"
!define MUI_WELCOMEPAGE_TEXT "Se instalará Job Hunter ${VERSION} para tu usuario, con todo lo que necesita para funcionar.$\r$\n$\r$\nLa primera vez que lo abras podrás elegir la IA que quieras utilizar."
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Abrir Job Hunter"
!define MUI_FINISHPAGE_RUN_FUNCTION Abrir
!define MUI_UNCONFIRMPAGE_TEXT_TOP "Se desinstalará Job Hunter. Tus datos (perfil, CV, ofertas y propuestas) se conservan en $LOCALAPPDATA\JobHunter."
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Spanish"

Function Abrir
    ExecShell "" "$SMPROGRAMS\Job Hunter\Job Hunter.lnk"
FunctionEnd

; Con el programa abierto no se pueden sustituir ni borrar sus archivos.
!macro CerrarPrograma
    IfFileExists "$INSTDIR\programa.py" 0 cerrado
    reintentar:
    nsExec::Exec '"$INSTDIR\python\python.exe" "$INSTDIR\programa.py" cerrar'
    Pop $0
    StrCmp $0 "0" cerrado
    MessageBox MB_ABORTRETRYIGNORE|MB_ICONEXCLAMATION "No se pudo cerrar Job Hunter. Si está abierto, ciérralo y reintenta. Si ya está cerrado, omite este paso." /SD IDIGNORE IDRETRY reintentar IDIGNORE cerrado
    Abort
    cerrado:
!macroend

!macro BorrarPrograma
    RMDir /r "$INSTDIR\python"
    RMDir /r "$INSTDIR\pango"
    RMDir /r "$INSTDIR\runner"
    RMDir /r "$INSTDIR\backend"
    RMDir /r "$INSTDIR\prompts"
    RMDir /r "$INSTDIR\web"
    RMDir /r "$INSTDIR\__pycache__"
    Delete "$INSTDIR\programa.py"
    Delete "$INSTDIR\VERSION"
    Delete "$INSTDIR\README.md"
    Delete "$INSTDIR\job-hunter.ico"
!macroend

Section
    SetShellVarContext current
    !insertmacro CerrarPrograma
    !insertmacro BorrarPrograma
    SetOutPath "$INSTDIR"
    File /r "${ARBOL}\*"
    WriteUninstaller "$INSTDIR\desinstalar.exe"

    CreateDirectory "$SMPROGRAMS\Job Hunter"
    CreateShortcut "$SMPROGRAMS\Job Hunter\Job Hunter.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\programa.py" abrir --escritorio' "$INSTDIR\job-hunter.ico"
    CreateShortcut "$SMPROGRAMS\Job Hunter\Cerrar Job Hunter.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\programa.py" cerrar --escritorio' "$INSTDIR\job-hunter.ico"
    CreateShortcut "$DESKTOP\Job Hunter.lnk" "$INSTDIR\python\pythonw.exe" '"$INSTDIR\programa.py" abrir --escritorio' "$INSTDIR\job-hunter.ico"

    WriteRegStr HKCU "${REGISTRO}" "DisplayName" "Job Hunter"
    WriteRegStr HKCU "${REGISTRO}" "DisplayVersion" "${VERSION}"
    WriteRegStr HKCU "${REGISTRO}" "DisplayIcon" "$INSTDIR\job-hunter.ico"
    WriteRegStr HKCU "${REGISTRO}" "UninstallString" '"$INSTDIR\desinstalar.exe"'
    WriteRegStr HKCU "${REGISTRO}" "QuietUninstallString" '"$INSTDIR\desinstalar.exe" /S'
    WriteRegDWORD HKCU "${REGISTRO}" "EstimatedSize" ${TAMANO}
    WriteRegDWORD HKCU "${REGISTRO}" "NoModify" 1
    WriteRegDWORD HKCU "${REGISTRO}" "NoRepair" 1
SectionEnd

Section "Uninstall"
    SetShellVarContext current
    !insertmacro CerrarPrograma
    !insertmacro BorrarPrograma
    Delete "$INSTDIR\desinstalar.exe"
    RMDir "$INSTDIR"
    RMDir /r "$SMPROGRAMS\Job Hunter"
    Delete "$DESKTOP\Job Hunter.lnk"
    DeleteRegKey HKCU "${REGISTRO}"
SectionEnd
