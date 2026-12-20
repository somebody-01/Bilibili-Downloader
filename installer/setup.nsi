; Derived from Xournal++ 1.3.8 NSIS wizard / Personal edition.
; NSIS template only: GPL-2.0-or-later. Application and dependencies retain their own licenses.
; Each product has a separate install identity and explicit uninstall manifest.
Unicode true
ManifestDPIAware true
ManifestSupportedOS all
CRCCheck force
SetCompressor /FINAL zlib
SetCompress force
SetOverwrite off
ShowInstDetails show
ShowUninstDetails show
!include "MUI2.nsh"
!include "x64.nsh"
!include "LogicLib.nsh"
!include "FileFunc.nsh"
!include "Sections.nsh"
!define PRODUCT "B站下载器"
!define VER "v1.0.2"
!define RELEASE "2026-12-21"
!define KEY "Software\LocalApps\BilibiliDownloader"
!define ARP "Software\Microsoft\Windows\CurrentVersion\Uninstall\LocalApps.BilibiliDownloader"
!define LAUNCHER "b站downloader.exe"
!define APPMARK ".BilibiliDownloader-nsis.ini"
!define MULTIUSER_INSTALLMODE_INSTDIR "Bilibili Downloader"
!define MULTIUSER_EXECUTIONLEVEL Highest
!define MULTIUSER_MUI
!define MULTIUSER_INSTALLMODE_COMMANDLINE
!define MULTIUSER_USE_PROGRAMFILES64
!define MULTIUSER_INSTALLMODE_DEFAULT_CURRENTUSER
!include "MultiUser.nsh"
!include "WinMessages.nsh"
Name "${PRODUCT} ${VER}"
OutFile "${OUTPUT_INSTALLER_FILE}"
BrandingText "Windows x64   /   ${VER}   /   ${RELEASE}"
VIProductVersion "1.0.2.0"
VIAddVersionKey "ProductName" "${PRODUCT}"
VIAddVersionKey "FileDescription" "${PRODUCT} 安装程序 · ${VER}"
VIAddVersionKey "ProductVersion" "${VER}"
VIAddVersionKey "FileVersion" "1.0.2.0"
VIAddVersionKey "LegalCopyright" "B站下载器 · 本地打包"
Var StartMenuFolder
Var DeskChosen
Var MenuChosen
Var OwnRoot
Var Invalid
Var Staged
Var CheckPath
Var LocalBase
Var Problems
Var Busy
Var FolderCreated
Var MenuCreated
!define MUI_ABORTWARNING
!define MUI_UNABORTWARNING
!define MUI_ICON "${APPICON}"
!define MUI_WELCOMEPAGE_TITLE "安装 B站下载器 v1.0.2"
!define MUI_WELCOMEPAGE_TEXT "包含下载器、FFmpeg、yt-dlp 和配套运行库。请仅下载已获得授权的内容。$\r$\n$\r$\n请选择安装范围、快捷方式和安装位置。仅当具备相应权限时，向导才会显示所有用户选项。$\r$\n$\r$\n请使用独立空目录。向导不会覆盖旧版或自动启动应用。"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_LICENSE "${GENERATED}\notice.txt"
!insertmacro MULTIUSER_PAGE_INSTALLMODE
!define MUI_COMPONENTSPAGE_TEXT_TOP "主程序为必选项。可以取消桌面快捷方式，稍后还可选择开始菜单位置。"
!insertmacro MUI_PAGE_COMPONENTS
!define MUI_DIRECTORYPAGE_TEXT_TOP "请选择独立的空文件夹。不会覆盖已有程序、下载或用户数据。"
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE CheckDirectoryPage
!insertmacro MUI_PAGE_DIRECTORY
!define MUI_STARTMENUPAGE_DEFAULTFOLDER "${PRODUCT}"
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE CheckMenuPage
!insertmacro MUI_PAGE_STARTMENU Application $StartMenuFolder
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TITLE "v1.0.2 安装完成"
!define MUI_FINISHPAGE_TEXT "B站下载器 已安装。可以使用所选快捷方式，或在安装目录中打开 b站downloader.exe。$\r$\n$\r$\n默认下载文件夹在当前用户的下载目录中。卸载时保留已下载内容。"
!insertmacro MUI_PAGE_FINISH
!define MUI_UNCONFIRMPAGE_TEXT_TOP "请先等待下载任务完成并退出下载器。卸载保留个人下载、缓存和用户文件。$\r$\n$\r$\n本次将移除程序、已登记的快捷方式和卸载信息。"
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!define MUI_FINISHPAGE_TEXT "已移除 B站下载器 的程序文件和安装登记。个人数据已保留。"
!insertmacro MUI_UNPAGE_FINISH
!insertmacro MUI_LANGUAGE "SimpChinese"

; Both the directory UI and the execution path call the same checks.
; No stock registry key is read for removal, and no previous uninstaller is run.
Function .onInit
    ${IfNot} ${RunningX64}
        MessageBox MB_ICONSTOP|MB_OK "此版本需要 64 位 Windows。" /SD IDOK
        Abort
    ${EndIf}
    SetRegView 64
    SetShellVarContext current
    StrCpy $LocalBase "$LOCALAPPDATA"
    !insertmacro MULTIUSER_INIT
    StrCpy $StartMenuFolder "${PRODUCT}"
    StrCpy $Staged 0
    StrCpy $DeskChosen 0
    StrCpy $MenuChosen 0
    StrCpy $MenuCreated 0
    ReadRegStr $0 HKCU "${ARP}" "InstallLocation"
    ReadRegStr $1 HKLM "${ARP}" "InstallLocation"
    ReadRegStr $2 HKCU "${KEY}" "InstallDir"
    ReadRegStr $3 HKLM "${KEY}" "InstallDir"
    ${If} $0 != ""
    ${OrIf} $1 != ""
    ${OrIf} $2 != ""
    ${OrIf} $3 != ""
        MessageBox MB_ICONEXCLAMATION|MB_OK "已通过此向导安装 B站下载器。若需再次安装或更换目录，请先在 Windows 设置中卸载这一版。" /SD IDOK
        Abort
    ${EndIf}
FunctionEnd

!macro MakePathCheck P
Function ${P}CheckAncestors
    ; $CheckPath must be an absolute local directory. Reject reparse points in its ancestry.
    StrCpy $Invalid ""
    StrCpy $0 $CheckPath
    StrCpy $1 $0 2 1
    ${If} $1 != ":\"
        StrCpy $Invalid "请选择本机磁盘上的文件夹。"
        Return
    ${EndIf}
    loop:
    StrLen $1 $0
    ${If} $1 <= 3
        Return
    ${EndIf}
    System::Call 'kernel32::GetFileAttributesW(w r0)i.r1'
    ${If} $1 != -1
        IntOp $2 $1 & 0x400
        IntOp $3 $1 & 0x10
        ${If} $2 != 0
        ${OrIf} $3 == 0
            StrCpy $Invalid "该路径包含链接、重定向或同名文件。请改用普通目录。"
            Return
        ${EndIf}
    ${EndIf}
    ${GetParent} "$0" $1
    StrCmp $1 $0 done
    StrCpy $0 $1
    Goto loop
    done:
FunctionEnd

Function ${P}ValidateMenu
    StrCpy $Invalid ""
    StrCpy $0 $StartMenuFolder 1
    ${If} $0 == ">"
        Return
    ${EndIf}
    StrLen $0 $StartMenuFolder
    ${If} $0 < 1
    ${OrIf} $0 > 86
        StrCpy $Invalid "请输入 1 至 86 个字符的开始菜单文件夹名称。"
        Return
    ${EndIf}
    ; Reject traversal, rooted names, shortcuts outside Programs and ambiguous folder names.
    StrCpy $0 $StartMenuFolder
    System::Call 'shlwapi::PathIsRelativeW(w r0)i.r1'
    System::Call 'shlwapi::StrStrW(w r0,w "..")p.r2'
    System::Call 'shlwapi::StrStrW(w r0,w ":")p.r3'
    StrCpy $4 $StartMenuFolder 1 -1
    ${If} $1 == 0
    ${OrIf} $2 != 0
    ${OrIf} $3 != 0
    ${OrIf} $4 == "."
    ${OrIf} $4 == " "
        StrCpy $Invalid "请为开始菜单选择有效的相对文件夹名称。"
        Return
    ${EndIf}
    StrCpy $CheckPath "$SMPROGRAMS\$StartMenuFolder"
    Call ${P}CheckAncestors
FunctionEnd
!macroend
!insertmacro MakePathCheck ""
!insertmacro MakePathCheck "un."

Function ValidateDestination
    StrCpy $Invalid ""
    StrLen $0 $INSTDIR
    ${If} $0 < 4
    ${OrIf} $0 > 140
        StrCpy $Invalid "安装路径需为本机子目录且不超过 140 个字符，以便完整写入运行库。"
        Return
    ${EndIf}
    ; Resolve a local path even when the last directory does not exist yet.
    ; NSIS GetFullPathName also requests the long name, which needs an existing path.
    StrCpy $0 "$INSTDIR"
    StrCpy $1 $0 2 1
    StrCmp $1 ":\" +3
    StrCpy $Invalid "请选择本机磁盘上的绝对路径。"
    Return
    System::Call 'kernel32::GetFullPathNameW(w r0, i ${NSIS_MAX_STRLEN}, w .r1, p 0)i.r2'
    ${If} $2 < 4
    ${OrIf} $2 >= ${NSIS_MAX_STRLEN}
        StrCpy $Invalid "无法解析安装路径。"
        Return
    ${EndIf}
    StrCpy $0 $1
    StrLen $1 $0
    ${If} $1 < 4
    ${OrIf} $1 > 140
        StrCpy $Invalid "无法解析安装路径。"
        Return
    ${EndIf}
    StrCpy $INSTDIR $0
    StrCpy $CheckPath $INSTDIR
    Call CheckAncestors
    StrCmp $Invalid "" +2
    Return
    StrCpy $0 "$INSTDIR"
    StrCpy $1 "$0" 3
    System::Call 'kernel32::GetDriveTypeW(w r1)i.r1'
    ${If} $1 != 3
        StrCpy $Invalid "请选择本机固定磁盘上的独立目录。"
        Return
    ${EndIf}
    System::Call 'kernel32::GetFileAttributesW(w r0)i.r1'
    StrCpy $FolderCreated 1
    ${If} $1 != -1
        StrCpy $FolderCreated 0
        System::Call 'shlwapi::PathIsDirectoryEmptyW(w r0)i.r1'
        ${If} $1 == 0
            StrCpy $Invalid "目标文件夹不为空。为保护已有程序和文件，请另选空目录。"
            Return
        ${EndIf}
    ${EndIf}
    StrCpy $0 $INSTDIR
    ancestor:
    StrLen $1 $0
    ${If} $1 <= 3
        Return
    ${EndIf}
    ${If} $0 == "$WINDIR"
    ${OrIf} $0 == "$LocalBase\Programs\BilibiliDownloader-2026-10-20"
    ${OrIf} ${FileExists} "$0\${LAUNCHER}"
    ${OrIf} ${FileExists} "$0\Uninstall.exe"
    ${OrIf} ${FileExists} "$0\${APPMARK}"
    ${OrIf} $0 == "$LocalBase\b站downloader"
    ${OrIf} $0 == "$PROFILE\Downloads\b站downloader"
        StrCpy $Invalid "此位置属于系统、其他应用或用户数据。请另选独立文件夹。"
        Return
    ${EndIf}
    ${If} $MultiUser.InstallMode == "CurrentUser"
        ${If} $0 == "$PROGRAMFILES64"
        ${OrIf} $0 == "$PROGRAMFILES32"
            StrCpy $Invalid "当前用户模式请使用个人可写目录。安装到 Program Files 请选择所有用户模式。"
            Return
        ${EndIf}
    ${Else}
        ${If} $0 == "$PROFILE"
            StrCpy $Invalid "所有用户模式请选择公共目录，或返回范围页选择仅为当前用户安装。"
            Return
        ${EndIf}
    ${EndIf}
    ${GetParent} "$0" $1
    StrCmp $0 $1 end
    StrCpy $0 $1
    Goto ancestor
    end:
FunctionEnd
Function CheckDirectoryPage
    Call ValidateDestination
    ${If} $Invalid != ""
        MessageBox MB_ICONEXCLAMATION|MB_OK "$Invalid" /SD IDOK
        Abort
    ${EndIf}
FunctionEnd
Function CheckMenuPage
    Call ValidateMenu
    ${If} $Invalid != ""
        MessageBox MB_ICONEXCLAMATION|MB_OK "$Invalid" /SD IDOK
        Abort
    ${EndIf}
FunctionEnd

!macro NotifyShell
    System::Call 'shell32::SHChangeNotify(i 0x08000000, i 0, p 0, p 0)'
!macroend
!macro RememberLink LINK ID
    GetFileTime "${LINK}" $R8 $R9
    WriteRegStr SHCTX "${KEY}" "Link.${ID}" "$R8/$R9"
!macroend
!macro RemoveLink LINK ID
    ; Keep any link the user subsequently edited or replaced.
    ClearErrors
    ReadRegStr $R7 SHCTX "${KEY}" "Link.${ID}"
    GetFileTime "${LINK}" $R8 $R9
    ${IfNot} ${Errors}
    ${AndIf} "$R8/$R9" == "$R7"
        Delete "${LINK}"
    ${EndIf}
    ClearErrors
!macroend

Section -Validate
    Call CheckDirectoryPage
    Call CheckMenuPage
    StrCpy $0 $StartMenuFolder 1
    ${If} $0 != ">"
        ${If} ${FileExists} "$SMPROGRAMS\$StartMenuFolder\${PRODUCT}.lnk"
        ${OrIf} ${FileExists} "$SMPROGRAMS\$StartMenuFolder\卸载 ${PRODUCT}.lnk"
            Abort "同名开始菜单快捷方式已存在。请另选文件夹。"
        ${EndIf}
    ${EndIf}
    ClearErrors
    CreateDirectory "$INSTDIR"
    IfErrors 0 +2
    Abort "创建目录失败。请检查路径与写入权限。"
    ; Check again after directory creation so junctions and existing files cannot be merged.
    StrCpy $OwnRoot $FolderCreated
    Call CheckDirectoryPage
    ClearErrors
    WriteINIStr "$INSTDIR\${APPMARK}" "LocalApps" "Identity" "LocalApps.BilibiliDownloader.1"
    WriteINIStr "$INSTDIR\${APPMARK}" "LocalApps" "Scope" "$MultiUser.InstallMode"
    WriteINIStr "$INSTDIR\${APPMARK}" "LocalApps" "CreatedRoot" "$OwnRoot"
    IfErrors 0 +2
    Abort "不能写入安装目录。请选用可写的空文件夹。"
    StrCpy $Staged 1
SectionEnd

Section "B站下载器 主程序" Core
    SectionIn RO
    ClearErrors
    SetOutPath "$INSTDIR"
    IfErrors 0 +2
    Abort "无法写入所选目录。"
    File /r "${PAYLOAD}\*"
    IfErrors 0 +2
    Abort "无法完整写入程序文件。"
    SetOutPath "$INSTDIR"
    ClearErrors
    WriteUninstaller "$INSTDIR\Uninstall.exe"
    IfErrors 0 +2
    Abort "创建卸载程序失败。"
SectionEnd
Section "桌面快捷方式" Desktop
    ${IfNot} ${FileExists} "$DESKTOP\${PRODUCT}.lnk"
        SetOutPath "$INSTDIR"
        ClearErrors
        CreateShortcut "$DESKTOP\${PRODUCT}.lnk" "$INSTDIR\${LAUNCHER}"
        !insertmacro RememberLink "$DESKTOP\${PRODUCT}.lnk" "Desktop"
        IfErrors 0 +2
        Abort "创建桌面快捷方式失败。"
        StrCpy $DeskChosen 1
    ${Else}
        DetailPrint "桌面已有同名快捷方式，已保留。"
    ${EndIf}
SectionEnd
Section -Finalize
    SetOutPath "$INSTDIR"
    !insertmacro MUI_STARTMENU_WRITE_BEGIN Application
        ${IfNot} ${FileExists} "$SMPROGRAMS\$StartMenuFolder\*.*"
            StrCpy $MenuCreated 1
        ${EndIf}
        ClearErrors
        CreateDirectory "$SMPROGRAMS\$StartMenuFolder"
        StrCpy $MenuChosen 1
        CreateShortcut "$SMPROGRAMS\$StartMenuFolder\${PRODUCT}.lnk" "$INSTDIR\${LAUNCHER}"
        CreateShortcut "$SMPROGRAMS\$StartMenuFolder\卸载 ${PRODUCT}.lnk" "$INSTDIR\Uninstall.exe"
        !insertmacro RememberLink "$SMPROGRAMS\$StartMenuFolder\${PRODUCT}.lnk" "Menu"
        !insertmacro RememberLink "$SMPROGRAMS\$StartMenuFolder\卸载 ${PRODUCT}.lnk" "Remove"
        IfErrors 0 +2
        Abort "创建开始菜单快捷方式失败。"
    !insertmacro MUI_STARTMENU_WRITE_END
    ClearErrors
    WriteRegStr SHCTX "${KEY}" "InstallDir" "$INSTDIR"
    WriteRegStr SHCTX "${KEY}" "Menu" "$StartMenuFolder"
    WriteRegStr SHCTX "${KEY}" "HasMenu" "$MenuChosen"
    WriteRegStr SHCTX "${KEY}" "MenuCreated" "$MenuCreated"
    WriteRegStr SHCTX "${KEY}" "HasDesktop" "$DeskChosen"
    WriteRegStr SHCTX "${ARP}" "DisplayName" "${PRODUCT}"
    WriteRegStr SHCTX "${ARP}" "DisplayVersion" "${VER}"
    WriteRegStr SHCTX "${ARP}" "DisplayIcon" '"$INSTDIR\${LAUNCHER}",0'
    WriteRegStr SHCTX "${ARP}" "Publisher" "本地构建"
    WriteRegStr SHCTX "${ARP}" "InstallLocation" "$INSTDIR"
    WriteRegStr SHCTX "${ARP}" "UninstallString" '"$INSTDIR\Uninstall.exe" /$MultiUser.InstallMode'
    WriteRegDWORD SHCTX "${ARP}" "NoModify" 1
    WriteRegDWORD SHCTX "${ARP}" "NoRepair" 1
    WriteRegDWORD SHCTX "${ARP}" "EstimatedSize" ${SIZE_KIB}
    IfErrors 0 +2
    Abort "无法登记卸载信息。"
    !insertmacro NotifyShell
    StrCpy $Staged 0
SectionEnd

!insertmacro MUI_FUNCTION_DESCRIPTION_BEGIN
    !insertmacro MUI_DESCRIPTION_TEXT ${Core} "包含下载器、FFmpeg、yt-dlp 和配套运行库。请仅下载已获得授权的内容。"
    !insertmacro MUI_DESCRIPTION_TEXT ${Desktop} "在桌面创建启动快捷方式。已存在同名快捷方式时将保留原项。"
!insertmacro MUI_FUNCTION_DESCRIPTION_END

!macro RemoveRegistration
    ${If} $MenuChosen == 1
        !insertmacro RemoveLink "$SMPROGRAMS\$StartMenuFolder\${PRODUCT}.lnk" "Menu"
        !insertmacro RemoveLink "$SMPROGRAMS\$StartMenuFolder\卸载 ${PRODUCT}.lnk" "Remove"
        ${If} $MenuCreated == 1
            RMDir "$SMPROGRAMS\$StartMenuFolder"
        ${EndIf}
    ${EndIf}
    ${If} $DeskChosen == 1
        !insertmacro RemoveLink "$DESKTOP\${PRODUCT}.lnk" "Desktop"
    ${EndIf}
    DeleteRegKey SHCTX "${KEY}"
    DeleteRegKey SHCTX "${ARP}"
    !insertmacro NotifyShell
    ClearErrors
!macroend

; File names are generated at build time. No wildcard or recursive root deletion.
!macro GuardFolder REL
    StrCpy $0 "$INSTDIR\${REL}"
    System::Call 'kernel32::GetFileAttributesW(w r0)i.r1'
    ${If} $1 != -1
        IntOp $2 $1 & 0x400
        ${If} $2 != 0
            StrCpy $Invalid "安装目录中存在重定向，已停止自动清理。"
            Return
        ${EndIf}
    ${EndIf}
!macroend
!macro FolderGuard P
Function ${P}CheckTree
    StrCpy $CheckPath $INSTDIR
    Call ${P}CheckAncestors
    StrCmp $Invalid "" +2
    Return
    !include "${GENERATED}\guard.nsh"
FunctionEnd
!macroend
!insertmacro FolderGuard ""
!insertmacro FolderGuard "un."

!macro RemovePayload
    SetOutPath "$TEMP"
    ClearErrors
    SetDetailsPrint none
    !include "${GENERATED}\files.nsh"
    IfErrors 0 +2
    StrCpy $Problems 1
    !include "${GENERATED}\folders.nsh"
    SetDetailsPrint both
    ClearErrors
!macroend
!macro FinalFiles
    Delete "$INSTDIR\${APPMARK}"
    Delete "$INSTDIR\Uninstall.exe"
    ${If} $OwnRoot == 1
        RMDir "$INSTDIR"
    ${EndIf}
!macroend
Function .onInstFailed
    ${If} $Staged == 1
        Call CheckTree
        ${If} $Invalid == ""
            !insertmacro RemoveRegistration
            !insertmacro RemovePayload
            !insertmacro FinalFiles
        ${EndIf}
    ${EndIf}
FunctionEnd

Function un.onInit
    SetRegView 64
    !insertmacro MULTIUSER_UNINIT
    ReadINIStr $0 "$INSTDIR\${APPMARK}" "LocalApps" "Identity"
    StrCmp $0 "LocalApps.BilibiliDownloader.1" 0 bad
    ReadINIStr $0 "$INSTDIR\${APPMARK}" "LocalApps" "Scope"
    ${If} $0 == "AllUsers"
        ${If} $MultiUser.Privileges != "Admin"
        ${AndIf} $MultiUser.Privileges != "Power"
            MessageBox MB_OK|MB_ICONSTOP "请用管理员权限卸载所有用户版本。" /SD IDOK
            Abort
        ${EndIf}
        Call un.MultiUser.InstallMode.AllUsers
    ${ElseIf} $0 == "CurrentUser"
        Call un.MultiUser.InstallMode.CurrentUser
    ${Else}
        Goto bad
    ${EndIf}
    ReadRegStr $0 SHCTX "${KEY}" "InstallDir"
    ReadRegStr $1 SHCTX "${ARP}" "InstallLocation"
    StrCmp $0 "$INSTDIR" 0 bad
    StrCmp $1 "$INSTDIR" 0 bad
    ReadINIStr $OwnRoot "$INSTDIR\${APPMARK}" "LocalApps" "CreatedRoot"
    ReadRegStr $DeskChosen SHCTX "${KEY}" "HasDesktop"
    ReadRegStr $MenuChosen SHCTX "${KEY}" "HasMenu"
    ReadRegStr $MenuCreated SHCTX "${KEY}" "MenuCreated"
    ReadRegStr $StartMenuFolder SHCTX "${KEY}" "Menu"
    ${If} $MenuChosen == 1
        StrCpy $0 $StartMenuFolder 1
        StrCmp $0 ">" bad
        Call un.ValidateMenu
        StrCmp $Invalid "" 0 bad
    ${EndIf}
    Return
    bad:
    MessageBox MB_ICONSTOP|MB_OK "标记、安装目录与卸载登记不匹配。为保护其他文件，已停止卸载。" /SD IDOK
    Abort
FunctionEnd

!macro CheckInUse FILE
    ${If} ${FileExists} "$INSTDIR\${FILE}"
        StrCpy $0 "$INSTDIR\${FILE}"
        System::Call 'kernel32::CreateFileW(w r0,i 0x40000000,i 0,p 0,i 3,i 0,p 0)p.r1'
        ${If} $1 == -1
            StrCpy $Busy 1
        ${Else}
            System::Call 'kernel32::CloseHandle(p r1)'
        ${EndIf}
    ${EndIf}
!macroend
Section "Uninstall"
    StrCpy $Problems 0
    StrCpy $Busy 0
    Call un.CheckTree
    ${If} $Invalid != ""
        MessageBox MB_OK|MB_ICONSTOP "$Invalid" /SD IDOK
        Abort
    ${EndIf}
    !insertmacro CheckInUse "_internal\bin\ffmpeg.exe"
    !insertmacro CheckInUse "_internal\bin\yt-dlp.exe"
    !insertmacro CheckInUse "${LAUNCHER}"
    !insertmacro CheckInUse "${APPMARK}"
    ${If} $Busy == 1
        MessageBox MB_OK|MB_ICONEXCLAMATION "程序仍在运行或无法写入。请退出本程序、检查权限后再试。" /SD IDOK
        Abort
    ${EndIf}
    DetailPrint "仅移除本版登记的程序文件，保留个人数据。"
    !insertmacro RemovePayload
    ${If} $Problems != 0
        MessageBox MB_ICONEXCLAMATION|MB_OK "部分文件被占用或无法删除。卸载入口已保留，请关闭相关进程后重试。" /SD IDOK
        Abort
    ${EndIf}
    ClearErrors
    Delete "$INSTDIR\Uninstall.exe"
    ${If} ${Errors}
        MessageBox MB_ICONEXCLAMATION|MB_OK "卸载程序仍被占用。已保留卸载登记，请关闭占用后再试。" /SD IDOK
        Abort
    ${EndIf}
    !insertmacro RemoveRegistration
    Delete "$INSTDIR\${APPMARK}"
    ${If} $OwnRoot == 1
        RMDir "$INSTDIR"
    ${EndIf}
SectionEnd


