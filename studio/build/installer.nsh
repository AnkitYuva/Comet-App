!include WinMessages.nsh

# Keep our controls separate from NSIS/Nsis7z's per-phase progress controls.
# The app-builder-lib patch supplies extraction callbacks and a copy-complete hook.
!macro customPageAfterChangeDir
  !define MUI_PAGE_CUSTOMFUNCTION_SHOW CometInstallProgressStart
  !define MUI_PAGE_CUSTOMFUNCTION_LEAVE CometInstallProgressFinish
!macroend

!macro customHeader
  Var cometInstallerLog
  !ifndef BUILD_UNINSTALLER
    Var cometProgressBar
    Var cometProgressText
    Var cometProgress
    Var cometProgressNext
    Var cometProgressPhase
    Var cometExtractCompleted
    Var cometExtractTotal

    Function CometInstallProgressStart
      System::Store S
      # Use the existing page geometry/font so Windows scaling is respected.
      System::Call '*(i, i, i, i) p .r0'
      System::Call 'user32::GetWindowRect(p $mui.InstFilesPage.ProgressBar, p r0)'
      System::Call 'user32::MapWindowPoints(p 0, p $mui.InstFilesPage, p r0, i 2)'
      System::Call '*$0(i .r1, i .r2, i .r3, i .r4)'
      IntOp $3 $3 - $1
      IntOp $4 $4 - $2
      ShowWindow $mui.InstFilesPage.ProgressBar ${SW_HIDE}
      System::Call 'user32::CreateWindowExW(i 0, w "msctls_progress32", w "", i 0x50000000, i r1, i r2, i r3, i r4, p $mui.InstFilesPage, p 0, p 0, p 0) p .s'
      Pop $cometProgressBar
      SendMessage $cometProgressBar ${PBM_SETRANGE32} 0 100
      System::Call 'user32::GetWindowRect(p $mui.InstFilesPage.Text, p r0)'
      System::Call 'user32::MapWindowPoints(p 0, p $mui.InstFilesPage, p r0, i 2)'
      System::Call '*$0(i .r1, i .r2, i .r3, i .r4)'
      IntOp $3 $3 - $1
      IntOp $4 $4 - $2
      ShowWindow $mui.InstFilesPage.Text ${SW_HIDE}
      System::Call 'user32::CreateWindowExW(i 0, w "STATIC", w "", i 0x50000000, i r1, i r2, i r3, i r4, p $mui.InstFilesPage, p 0, p 0, p 0) p .s'
      Pop $cometProgressText
      SendMessage $mui.InstFilesPage.Text ${WM_GETFONT} 0 0 $1
      SendMessage $cometProgressText ${WM_SETFONT} $1 1
      System::Free $0
      StrCpy $cometProgress 0
      StrCpy $cometProgressNext 0
      StrCpy $cometProgressPhase "$(cometPreparing)"
      Call CometInstallProgressUpdate
      System::Store L
    FunctionEnd

    Function CometInstallProgressUpdate
      IfSilent progress_update_done
      # Retry callbacks and native progress resets must never move us backwards.
      ${If} $cometProgressNext > $cometProgress
        StrCpy $cometProgress $cometProgressNext
      ${EndIf}
      SendMessage $cometProgressBar ${PBM_SETPOS} $cometProgress 0
      ${If} $cometProgress == 100
        SendMessage $cometProgressText ${WM_SETTEXT} 0 "STR:$(cometComplete) 100%"
      ${Else}
        SendMessage $cometProgressText ${WM_SETTEXT} 0 "STR:$(cometInstalling) $cometProgress% ($cometProgressPhase)"
      ${EndIf}
      progress_update_done:
    FunctionEnd

    Function CometExtractProgress
      # Nsis7z pushes completed bytes followed by total bytes. Always consume
      # both, including silent installations. Use 64-bit math for large payloads.
      Pop $cometExtractCompleted
      Pop $cometExtractTotal
      System::Store S
      ${If} $cometExtractTotal != 0
        System::Int64Op $cometExtractCompleted * 75
        Pop $1
        System::Int64Op $1 / $cometExtractTotal
        Pop $cometProgressNext
        IntOp $cometProgressNext $cometProgressNext + 10
        ${If} $cometProgressNext > 85
          StrCpy $cometProgressNext 85
        ${EndIf}
        Call CometInstallProgressUpdate
      ${EndIf}
      System::Store L
    FunctionEnd

    Function CometInstallProgressFinish
      # The leave callback also runs on failure. Only success may show 100%.
      IfAbort progress_done
      StrCpy $cometProgressNext 100
      StrCpy $cometProgressPhase "$(cometComplete)"
      Call CometInstallProgressUpdate
      progress_done:
    FunctionEnd
  !endif
!macroend

!macro customExtractUsing7za FILE
  StrCpy $cometProgressNext 10
  StrCpy $cometProgressPhase "$(cometExtracting)"
  Call CometInstallProgressUpdate
  Push $R9
  GetFunctionAddress $R9 CometExtractProgress
  Nsis7z::ExtractWithCallback "${FILE}" $R9
  Pop $R9
  StrCpy $cometProgressNext 85
  StrCpy $cometProgressPhase "$(cometCopying)"
  Call CometInstallProgressUpdate
!macroend

!macro customAppFilesCopied
  StrCpy $cometProgressNext 95
  StrCpy $cometProgressPhase "$(cometFinalizing)"
  Call CometInstallProgressUpdate
!macroend

!macro customInstall
  StrCpy $cometProgressNext 99
  Call CometInstallProgressUpdate
!macroend

!macro CometLogDirectory
  # Use an administrator-owned directory when setup or the uninstaller is elevated.
  StrCpy $2 "$TEMP"
  System::Call 'shell32::IsUserAnAdmin() i.r1'
  ${If} $1 != 0
    StrCpy $2 "$WINDIR\Logs"
  ${EndIf}
!macroend

!macro CometUseParentLog
  ${If} $cometInstallerLog == ""
    System::Store S
    ReadEnvStr $3 "COMET_INSTALL_LOG_ID"
    StrLen $4 $3
    ${If} $4 > 0
    ${AndIf} $4 <= 4
      # Accept only a short hex ID, then reconstruct the path at this privilege level.
      System::Call 'msvcrt::wcsspn(w r3, w "0123456789ABCDEFabcdef") i.r5 ?c'
      ${If} $4 == $5
        !insertmacro CometLogDirectory
        System::Call 'kernel32::GetFileAttributesW(w "$2\COMET$3.tmp") i.r5'
        IntOp $4 $5 & 0x410
        ${If} $5 != -1
        ${AndIf} $4 == 0
          StrCpy $cometInstallerLog "$2\COMET$3.tmp"
        ${EndIf}
      ${EndIf}
    ${EndIf}
    System::Store L
  ${EndIf}
!macroend

!macro CometLog MESSAGE
  DetailPrint "${MESSAGE}"
  System::Store S
  ${If} $cometInstallerLog == ""
    !insertmacro CometLogDirectory
    System::Call 'kernel32::GetTempFileNameW(w r2, w "COMET", i 0, w .r0) i.r1'
    ${If} $1 != 0
      StrCpy $cometInstallerLog $0
    ${EndIf}
  ${EndIf}
  ${If} $cometInstallerLog != ""
    ClearErrors
    FileOpen $0 "$cometInstallerLog" a
    ${IfNot} ${Errors}
      FileSeek $0 0 END
      FileWriteUTF16LE /BOM $0 "${MESSAGE}$\r$\n"
      FileClose $0
    ${EndIf}
  ${EndIf}
  System::Store L
!macroend

!macro CometRunHelper COMMAND
  InitPluginsDir
  File /oname=$PLUGINSDIR\comet-installer-process-helper.exe "${BUILD_RESOURCES_DIR}\..\.runtime\installer-process-helper.exe"
  nsExec::Exec /TIMEOUT=15000 `"$PLUGINSDIR\comet-installer-process-helper.exe" --log "$cometInstallerLog" ${COMMAND}`
  Pop $R0
  !insertmacro CometLog "helper exit=$R0"
!macroend

!macro CometPrepareProcesses ROOT
  System::Store S
  !insertmacro CometLog "process-check directory=${ROOT}"
  ${Do}
    !insertmacro CometRunHelper 'probe "${ROOT}" "${APP_EXECUTABLE_FILENAME}"'
    ${If} $R0 == 10
      ${IfNot} ${isUpdated}
        MessageBox MB_OKCANCEL|MB_ICONEXCLAMATION "$(appRunning)" /SD IDOK IDOK +3
        SetErrorLevel 2
        Quit
      ${EndIf}
      DetailPrint "$(appClosing)"
      !insertmacro CometRunHelper 'close "${ROOT}" "${APP_EXECUTABLE_FILENAME}"'
      ${If} $R0 == 0
        StrCpy $R1 0
        ${DoWhile} $R1 < 30
          Sleep 1000
          !insertmacro CometRunHelper 'probe "${ROOT}" "${APP_EXECUTABLE_FILENAME}"'
          IntOp $R1 $R1 + 1
          ${If} $R0 != 10
            ${ExitDo}
          ${EndIf}
        ${Loop}
      ${EndIf}
    ${EndIf}
    ${If} $R0 == 11
      !insertmacro CometRunHelper 'clean "${ROOT}" "${APP_EXECUTABLE_FILENAME}"'
    ${EndIf}
    ${If} $R0 == 10
      # A still-running main process may have unsaved work. Force requires consent.
      StrCpy $R1 0
      MessageBox MB_YESNO|MB_ICONEXCLAMATION "$(cometForceClose)" /SD IDNO IDNO +2
      StrCpy $R1 1
      ${If} $R1 == 1
        !insertmacro CometRunHelper 'force "${ROOT}" "${APP_EXECUTABLE_FILENAME}"'
      ${EndIf}
    ${EndIf}
    ${If} $R0 == 0
      ${ExitDo}
    ${EndIf}
    MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$(appProcessCheckFailed)$\r$\n$cometInstallerLog" /SD IDCANCEL IDRETRY +3
    SetErrorLevel 2
    Quit
  ${Loop}
  System::Store L
!macroend

!macro customCheckAppRunning
  !ifdef BUILD_UNINSTALLER
    !insertmacro CometUseParentLog
  !endif
  !insertmacro CometPrepareProcesses "$INSTDIR"
!macroend

!macro customOldUninstallPrepare
  !insertmacro CometPrepareProcesses "$installationDir"
  System::Store S
  System::Call 'shlwapi::PathFindFileNameW(w "$cometInstallerLog") w.r0'
  StrCpy $0 $0 -4 3
  System::Call 'kernel32::SetEnvironmentVariableW(w "COMET_INSTALL_LOG_ID", w r0)'
  System::Store L
!macroend

!macro customOldUninstallFinished
  System::Call 'kernel32::SetEnvironmentVariableW(w "COMET_INSTALL_LOG_ID", p 0)'
!macroend

!macro customOldUninstallerLaunchFailed
  !insertmacro customOldUninstallFinished
  !insertmacro CometLog "old-uninstaller-launch-failed path=$uninstallerFileName"
  # A missing legacy uninstaller can be repaired by installing again.
  ${If} ${FileExists} "$uninstallerFileName"
  ${OrIf} ${FileExists} "$uninstallerFileNameTemp"
    MessageBox MB_OK|MB_ICONEXCLAMATION "$(cometOldUninstallerLaunchFailed)$\r$\n$cometInstallerLog" /SD IDOK
    SetErrorLevel 2
    Quit
  ${EndIf}
!macroend

!macro customOldUninstallRetryFailed
  !insertmacro CometLog "old-uninstaller-retries-exhausted exit=$R0 directory=$installationDir"
  System::Store S
  !insertmacro CometRunHelper 'legacy-owners "$installationDir" "${APP_EXECUTABLE_FILENAME}"'
  System::Store L
  MessageBox MB_RETRYCANCEL|MB_ICONEXCLAMATION "$(cometOldCleanupFailed)$\r$\n$cometInstallerLog" /SD IDCANCEL IDRETRY OneMoreAttempt
  SetErrorLevel 2
  Quit
!macroend

!macro customMoveOldFile SOURCE DESTINATION
  System::Store S
  # NSIS Rename does not expose the Win32 error. Retry only a failed move.
  System::Call 'kernel32::MoveFileW(w "${SOURCE}", w "${DESTINATION}") i.r0 ?e'
  Pop $1
  ${If} $0 == 0
    # The running uninstaller may be the only file that cannot move.
    ${If} "${SOURCE}" != "$INSTDIR\${UNINSTALL_FILENAME}"
      !insertmacro CometUseParentLog
      !insertmacro CometLog "old-file-move-failed path=${SOURCE} win32-error=$1"
      ${If} $1 == 32
      ${OrIf} $1 == 33
      ${OrIf} $1 == 5
        !insertmacro CometRunHelper 'owners "${SOURCE}"'
      ${EndIf}
    ${EndIf}
    System::Store L
    SetErrors
  ${Else}
    System::Store L
    ClearErrors
  ${EndIf}
!macroend
