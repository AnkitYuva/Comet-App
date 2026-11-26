; Custom NSIS include for Comet installer
; This file is included by the NSIS installer to add custom functionality

!ifndef CUSTOM_INSTALLER_NSH
!define CUSTOM_INSTALLER_NSH

; Custom pages
!define MUI_CUSTOMFUNCTION_PRE_INSTFILES PreInstall
!define MUI_CUSTOMFUNCTION_POST_INSTFILES PostInstall

; Pre-install: check for running instances
Function PreInstall
  ; Check if Comet is already running
  FindWindow $0 "Comet" ""
  StrCmp $0 0 +3
    MessageBox MB_OK|MB_ICONWARNING "Comet is currently running. Please close it before installing." IDOK
    Abort
FunctionEnd

; Post-install: create additional shortcuts, register protocol handlers
Function PostInstall
  ; Create Start Menu folder
  CreateDirectory "$SMPROGRAMS\Comet"

  ; Create Uninstall shortcut in Start Menu
  CreateShortcut "$SMPROGRAMS\Comet\Uninstall Comet.lnk" "$INSTDIR\Uninstall.exe" "" "$INSTDIR\Uninstall.exe" 0

  ; Create Documentation shortcut
  CreateShortcut "$SMPROGRAMS\Comet\Comet Documentation.lnk" "https://github.com/CometContributors/Comet" "" "$INSTDIR\Comet.exe" 0

  ; Register as default handler for .comet files (optional)
  ; WriteRegStr HKCU "Software\Classes\.comet" "" "Comet.Project"
  ; WriteRegStr HKCU "Software\Classes\Comet.Project\shell\open\command" "" '"$INSTDIR\Comet.exe" "%1"'

  ; Register protocol handler for comet:// URLs (optional)
  ; WriteRegStr HKCU "Software\Classes\comet" "" "URL:Comet Protocol"
  ; WriteRegStr HKCU "Software\Classes\comet" "URL Protocol" ""
  ; WriteRegStr HKCU "Software\Classes\comet\shell\open\command" "" '"$INSTDIR\Comet.exe" "%1"'

  ; Add to PATH (optional - requires admin)
  ; System::Call 'kernel32::GetEnvironmentVariable(t "PATH", t .r0, i ${NSIS_MAX_STRLEN}) i.r1'
  ; StrCmp $1 0 +3
  ;   StrStr $2 $0 "$INSTDIR"
  ;   StrCmp $2 "" +2
  ;     goto +3
  ;   System::Call 'kernel32::SetEnvironmentVariable(t "PATH", t "$0;$INSTDIR")'

FunctionEnd

; Custom uninstall functionality
!define MUI_CUSTOMFUNCTION_PRE_UNINST PreUninstall
!define MUI_CUSTOMFUNCTION_POST_UNINST PostUninstall

Function PreUninstall
  ; Check if Comet is running
  FindWindow $0 "Comet" ""
  StrCmp $0 0 +3
    MessageBox MB_OK|MB_ICONWARNING "Comet is currently running. Please close it before uninstalling." IDOK
    Abort
FunctionEnd

Function PostUninstall
  ; Clean up Start Menu folder
  RMDir /r "$SMPROGRAMS\Comet"

  ; Clean up protocol handler (if registered)
  ; DeleteRegKey HKCU "Software\Classes\comet"
  ; DeleteRegKey HKCU "Software\Classes\.comet"
  ; DeleteRegKey HKCU "Software\Classes\Comet.Project"

  ; Clean up firewall rules (if any)
  ; execWait '"$SYSDIR\netsh.exe" advfirewall firewall delete rule name="Comet"'

FunctionEnd

!endif