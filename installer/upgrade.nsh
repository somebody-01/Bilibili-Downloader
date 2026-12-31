; Installer only. Keep the old installation read-only until the verified helper takes over.
; This file is shared by the independently packaged NSIS installers.
Var DetectedScope
Var UpgradeScope
Var UpgradeScopeText
Var PreviousDir
Var PreviousVersion
Var UpgradeConfirmed
Var UpgradeResult
!define UPGRADE_RECOVERY_NOTE "上次升级可能中断，或部分文件未能自动恢复。请勿启动、卸载或再次升级程序。请保留原安装目录、.upgrade-… 文件夹及其中的旧版文件，联系维护者核对 rollback.txt 和备份后再恢复。"

; A partial or ambiguous registration must never fall back to a new installation.
Function DetectRegistration
    StrCpy $DetectedScope ""
    ${IfNot} HKCU ${RegKeyIsEmpty} "${KEY}"
    ${OrIfNot} HKCU ${RegKeyIsEmpty} "${ARP}"
        StrCpy $DetectedScope CurrentUser
    ${EndIf}
    ${IfNot} HKLM ${RegKeyIsEmpty} "${KEY}"
    ${OrIfNot} HKLM ${RegKeyIsEmpty} "${ARP}"
        ${If} $DetectedScope != ""
            StrCpy $DetectedScope Conflict
        ${Else}
            StrCpy $DetectedScope AllUsers
        ${EndIf}
    ${EndIf}
    ClearErrors
FunctionEnd

Function SelectUpgrade
    StrCpy $UpgradeScope ""
    StrCpy $UpgradeConfirmed 0
    ${If} $DetectedScope == ""
        Return
    ${EndIf}
    ${If} $DetectedScope == "Conflict"
        Goto mismatch
    ${EndIf}
    ${If} $MultiUser.Parameters ${Contains} "/CurrentUser"
    ${AndIf} $DetectedScope != "CurrentUser"
        Goto mismatch
    ${EndIf}
    ${If} $MultiUser.Parameters ${Contains} "/AllUsers"
    ${AndIf} $DetectedScope != "AllUsers"
        Goto mismatch
    ${EndIf}

    ${If} $DetectedScope == "AllUsers"
        ${If} $MultiUser.Privileges != "Admin"
            MessageBox MB_ICONSTOP|MB_OK "升级所有用户版本需要管理员权限。请右键单击安装包，选择“以管理员身份运行”。" /SD IDOK
            SetErrorLevel 11
            Abort
        ${EndIf}
        Call MultiUser.InstallMode.AllUsers
        StrCpy $UpgradeScopeText "所有用户"
    ${Else}
        Call MultiUser.InstallMode.CurrentUser
        StrCpy $UpgradeScopeText "当前用户"
    ${EndIf}
    StrCmpS $MultiUser.InstallMode $DetectedScope 0 mismatch

    ClearErrors
    ReadRegStr $PreviousDir SHCTX "${KEY}" "InstallDir"
    ReadRegStr $0 SHCTX "${ARP}" "InstallLocation"
    ReadRegStr $1 SHCTX "${ARP}" "DisplayName"
    ReadRegStr $2 SHCTX "${ARP}" "UninstallString"
    ReadRegStr $PreviousVersion SHCTX "${ARP}" "DisplayVersion"
    IfErrors mismatch
    StrCmpS $0 $PreviousDir 0 mismatch
    StrCmpS $1 "${PRODUCT}" 0 mismatch
    StrCmpS $2 '"$PreviousDir\Uninstall.exe" /$DetectedScope' 0 mismatch
    ; Only exact releases with an embedded inventory may enter the upgrade path.
    !insertmacro CheckUpgradeSource
    ${If} $PreviousDir ${Contains} '$\"'
    ${OrIf} $PreviousDir ${EndsWith} "\"
        Goto mismatch
    ${EndIf}

    ; Check the exact registered path in both scopes, including ancestor junctions.
    StrCpy $INSTDIR $PreviousDir
    Call ValidateInstallPath
    StrCmp $Invalid "" 0 mismatch
    StrCmpS $INSTDIR $PreviousDir 0 mismatch
    StrCpy $0 "$INSTDIR\${APPMARK}"
    System::Call 'kernel32::GetFileAttributesW(w r0)i.r1'
    IntOp $1 $1 & 0x410
    StrCmp $1 0 0 mismatch
    ClearErrors
    ReadINIStr $0 "$INSTDIR\${APPMARK}" "${MARK_SECTION}" "Identity"
    ReadINIStr $1 "$INSTDIR\${APPMARK}" "${MARK_SECTION}" "Scope"
    ReadINIStr $2 "$INSTDIR\${APPMARK}" "${MARK_SECTION}" "CreatedRoot"
    IfErrors mismatch
    StrCmpS $0 "${MARK_ID}" 0 mismatch
    StrCmpS $1 $DetectedScope 0 mismatch
    ${If} $2 != "0"
    ${AndIf} $2 != "1"
        Goto mismatch
    ${EndIf}
    ; A previous interruption may have moved either executable to backup.
    IfFileExists "$INSTDIR\${LAUNCHER}" 0 missing
    IfFileExists "$INSTDIR\Uninstall.exe" 0 missing
    StrCpy $UpgradeScope $DetectedScope
    Return

    missing:
    IfFileExists "$INSTDIR\.upgrade-*" 0 mismatch
    MessageBox MB_ICONSTOP|MB_OK "升级未完成（错误 16）。$\r$\n$\r$\n${UPGRADE_RECOVERY_NOTE}" /SD IDOK
    SetErrorLevel 16
    Abort
    unsupported:
    MessageBox MB_ICONEXCLAMATION|MB_OK "此安装包支持将 ${PRODUCT} 从 ${UPGRADE_SOURCES} 直接升级到 ${VER}。当前版本不在支持列表中，未做更改。请核对已安装版本或下载更新的安装包。" /SD IDOK
    SetErrorLevel 11
    Abort
    mismatch:
    MessageBox MB_ICONSTOP|MB_OK "无法核实 ${PRODUCT} 的安装范围、目录或程序标记。请核对 Windows 设置中的安装记录，并用原安装账户重试。未做更改。" /SD IDOK
    SetErrorLevel 11
    Abort
FunctionEnd

Function FreshInstallPage
    ${If} $UpgradeScope != ""
        Abort
    ${EndIf}
FunctionEnd

Function ShowUpgrade
    ${If} $UpgradeScope == ""
        Abort
    ${EndIf}
    StrCpy $UpgradeConfirmed 0
    !insertmacro MUI_HEADER_TEXT "确认原地升级" "请核对版本、安装范围和位置。"
    nsDialogs::Create 1018
    Pop $0
    ${If} $0 == error
        MessageBox MB_ICONSTOP|MB_OK "无法显示升级确认页。未修改现有安装，请重新运行安装包。" /SD IDOK
        SetErrorLevel 14
        Quit
    ${EndIf}
    EnableWindow $mui.Button.Back 0
    SendMessage $mui.Button.Next ${WM_SETTEXT} 0 "STR:确认升级(&U)"
    ${NSD_CreateLabel} 0 2u 100% 13u "${PRODUCT}"
    Pop $0
    ${NSD_CreateLabel} 0 20u 100% 13u "已安装 $PreviousVersion     →     升级到 ${VER}"
    Pop $0
    ${NSD_CreateLabel} 0 38u 100% 13u "$UpgradeScopeText · 沿用原安装目录"
    Pop $0
    nsDialogs::CreateControl EDIT ${DEFAULT_STYLES}|${WS_TABSTOP}|${ES_MULTILINE}|${ES_READONLY}|${ES_AUTOVSCROLL}|${WS_VSCROLL} ${WS_EX_CLIENTEDGE} 0 52u 100% 34u "$PreviousDir"
    Pop $0
    ${NSD_CreateLabel} 0 93u 100% 27u "${UPGRADE_NOTE}"
    Pop $0
    ${NSD_CreateLabel} 0 124u 100% 13u "选择“取消”即可保留当前版本。"
    Pop $0
    nsDialogs::Show
FunctionEnd

Function ConfirmUpgrade
    StrCpy $UpgradeConfirmed 1
FunctionEnd

Function UpgradeProgress
    ${If} $UpgradeScope != ""
        !insertmacro MUI_HEADER_TEXT "正在升级到 ${VER}" "正在准备新文件并核对现有安装，请稍候。"
    ${EndIf}
FunctionEnd

Function UpgradeComplete
    ${If} $UpgradeScope != ""
        ${NSD_SetText} $mui.FinishPage.Title "升级完成"
        StrCpy $0 "${PRODUCT} 已升级到 ${VER}。$\r$\n$\r$\n已保留原安装目录、安装范围、个人设置和现有快捷方式。"
        ${If} $UpgradeResult == 17
            StrCpy $0 "$0$\r$\n$\r$\n旧版备份未完全清理。请保留安装目录中的 .upgrade-… 文件夹并联系维护者。请勿自行删除未经核实的文件。"
        ${EndIf}
        ${NSD_SetText} $mui.FinishPage.Text "$0"
    ${EndIf}
FunctionEnd

; The regular File /r and WriteUninstaller instructions see only this temporary
; directory. Never set the fresh-install rollback flag on this path.
Function PrepareUpgrade
    ${If} $UpgradeConfirmed != 1
    ${OrIf} ${Silent}
    ${OrIf} $UpgradeScope != $MultiUser.InstallMode
    ${OrIf} $PreviousDir S!= $INSTDIR
        SetErrorLevel 11
        Abort "升级未经确认或安装范围已改变，未修改现有安装。"
    ${EndIf}
    InitPluginsDir
    StrCmp $PLUGINSDIR "" failed
    IfFileExists "$PLUGINSDIR\Upgrade.exe" failed
    StrCpy $0 "$PLUGINSDIR\payload"
    System::Call 'kernel32::CreateDirectoryW(w r0,p 0)i.r1'
    StrCmp $1 0 failed
    StrCpy $INSTDIR "$PLUGINSDIR\payload"
    ClearErrors
    File "/oname=$PLUGINSDIR\Upgrade.exe" "${GENERATED}\Upgrade.exe"
    IfErrors failed
    DetailPrint "正在准备 ${VER} 的程序文件。"
    Return
    failed:
    MessageBox MB_ICONSTOP|MB_OK "无法准备升级文件。请检查临时文件夹的权限和可用空间后重试。原安装未更改。" /SD IDOK
    SetErrorLevel 14
    Abort "无法准备升级文件。"
FunctionEnd

; NSIS also removes its private plug-in directory on exit.
Function CleanUpgrade
    SetOutPath "$TEMP"
    ${If} $PLUGINSDIR != ""
    ${AndIf} $INSTDIR S== "$PLUGINSDIR\payload"
        Delete "$PLUGINSDIR\Upgrade.exe"
        RMDir /r "$PLUGINSDIR\payload"
    ${EndIf}
    StrCpy $INSTDIR $PreviousDir
FunctionEnd

Function RunUpgrade
    SetOutPath "$PLUGINSDIR"
    DetailPrint "正在核对原程序文件并应用升级，请稍候。"
    ; NSIS can abbreviate the user profile in $TEMP. The helper requires a
    ; normalized path and separately pins and validates every directory.
    ; Keep the original $INSTDIR intact for CleanUpgrade.
    StrCpy $0 "$INSTDIR"
    System::Call 'kernel32::GetLongPathNameW(w r0, w .r1, i ${NSIS_MAX_STRLEN})i.r2'
    ${If} $2 == 0
    ${OrIf} $2 >= ${NSIS_MAX_STRLEN}
        StrCpy $UpgradeResult 10
    ${Else}
        ClearErrors
        ExecWait '"$PLUGINSDIR\Upgrade.exe" "$UpgradeScope" "$PreviousDir" "$1" "$PreviousVersion"' $UpgradeResult
        IfErrors 0 +2
        StrCpy $UpgradeResult 14
    ${EndIf}
    Call CleanUpgrade
    ; Code 17 is a committed upgrade with leftover backup files.
    ${If} $UpgradeResult == 0
    ${OrIf} $UpgradeResult == 17
        DetailPrint "已从 $PreviousVersion 升级到 ${VER}。"
        ${If} $UpgradeResult == 17
            DetailPrint "升级已成功，旧版备份未完全清理。请勿自行删除未经核实的文件。"
        ${EndIf}
        SetErrorLevel 0
        Return
    ${ElseIf} $UpgradeResult == 10
        StrCpy $0 "安装目录或临时目录不安全。请检查原路径、链接和写入权限后重试。"
    ${ElseIf} $UpgradeResult == 11
        StrCpy $0 "原版本、安装范围或程序标记与登记不符。请使用原安装账户核对 $PreviousVersion 的安装记录。"
    ${ElseIf} $UpgradeResult == 12
        StrCpy $0 "程序或相关文件仍被占用。请退出程序并关闭相关进程后重试。"
    ${ElseIf} $UpgradeResult == 13
        StrCpy $0 "原程序文件已更改或存在同名冲突。请先备份个人文件，核对原版程序文件后重试。"
    ${ElseIf} $UpgradeResult == 14
        StrCpy $0 "无法启动升级工具或新版文件校验失败。请检查可用空间并重新获取完整安装包。"
    ${ElseIf} $UpgradeResult == 15
        StrCpy $0 "升级失败，已回滚。请检查可用空间和目录权限，退出程序后重试。"
    ${ElseIf} $UpgradeResult == 16
        StrCpy $0 "${UPGRADE_RECOVERY_NOTE}"
    ${Else}
        StrCpy $0 "升级工具异常退出。请保留安装目录和恢复副本，记录错误代码并联系维护者。"
    ${EndIf}
    MessageBox MB_ICONSTOP|MB_OK "升级未完成（错误 $UpgradeResult）。$\r$\n$\r$\n$0" /SD IDOK
    SetErrorLevel $UpgradeResult
    Abort "$0"
FunctionEnd
