; Nov 安装 / 卸载程序（NSIS Modern UI 2）
; 构建时可通过 /D 覆盖以下变量：
;   makensis /DAPP_VERSION=0.9.4 /DSRC_ROOT="C:\path\to\Nov" /DOUT_FILE="...\InstallNov.exe" installer\Nov.nsi

Unicode true

!ifndef APP_VERSION
  !define APP_VERSION "0.9.4"
!endif
!ifndef SRC_ROOT
  !define SRC_ROOT ".."
!endif

!define APP_NAME "Nov"
!define APP_PUBLISHER "Nov"
!define APP_EXE "Nov.exe"
!define APP_ICON "${SRC_ROOT}\assets\nov.ico"
!ifndef OUT_FILE
  !define OUT_FILE "${SRC_ROOT}\release\Nov-${APP_VERSION}-win64\InstallNov.exe"
!endif
!define UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\Nov"
!define APP_KEY "Software\Nov"
!define APP_PATH_KEY "Software\Microsoft\Windows\CurrentVersion\App Paths\Nov.exe"

Name "${APP_NAME} ${APP_VERSION}"
Caption "${APP_NAME} ${APP_VERSION}"
OutFile "${OUT_FILE}"
InstallDir "$LOCALAPPDATA\Programs\Nov"
InstallDirRegKey HKCU "${APP_KEY}" "InstallDir"
RequestExecutionLevel user
ShowInstDetails nevershow
ShowUninstDetails nevershow
BrandingText "Nov · 十一月"
SetCompressor /SOLID lzma

VIProductVersion "${APP_VERSION}.0"
VIAddVersionKey "ProductName" "Nov"
VIAddVersionKey "CompanyName" "Nov"
VIAddVersionKey "FileDescription" "Nov 安装程序"
VIAddVersionKey "FileVersion" "${APP_VERSION}.0"
VIAddVersionKey "ProductVersion" "${APP_VERSION}"
VIAddVersionKey "LegalCopyright" "Nov"

!include "MUI2.nsh"
!include "LogicLib.nsh"
!include "nsDialogs.nsh"
!include "FileFunc.nsh"
!include "WinMessages.nsh"

!define MUI_ABORTWARNING
!define MUI_ICON "${APP_ICON}"
!define MUI_UNICON "${APP_ICON}"

; ---------------------------------------------------------------- 安装界面
!define MUI_WELCOMEPAGE_TITLE "欢迎安装 Nov ${APP_VERSION}"
!define MUI_WELCOMEPAGE_TEXT "Nov（十一月）是一款轻巧的 Windows 桌面翻译与查词工具。$\r$\n$\r$\n选中任意文字即可呼出弹窗，快速翻译、查词与朗读；翻译句子后还会给出句中的固定短语与重点结构，收藏的单词和长句都可以在生词本中完整回顾。$\r$\n$\r$\n点击「下一步」继续。你可以选择安装位置，以及是否创建桌面和开始菜单快捷方式。$\r$\n$\r$\n提示：请保持安装包中的 app 文件夹与本安装程序位于同一目录。"
!insertmacro MUI_PAGE_WELCOME

!define MUI_DIRECTORYPAGE_TEXT_TOP "请选择 Nov 的安装位置，然后点击「下一步」。"
!define MUI_DIRECTORYPAGE_TEXT_DESTINATION "安装位置："
!insertmacro MUI_PAGE_DIRECTORY

Page custom OptionsPageCreate OptionsPageLeave

!define MUI_PAGE_CUSTOMFUNCTION_SHOW HideInstProgressText
!insertmacro MUI_PAGE_INSTFILES

!define MUI_FINISHPAGE_TITLE "Nov ${APP_VERSION} 安装完成"
!define MUI_FINISHPAGE_TEXT "Nov 已成功安装到你的电脑。$\r$\n$\r$\n现在即可启动 Nov：在任意应用中选中文字，就会弹出翻译、查阅、朗读与收藏工具条。$\r$\n$\r$\n如需卸载，可在开始菜单中运行「卸载 Nov」，或在 Windows「设置 → 应用」中找到 Nov 进行卸载。"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "立即运行 Nov"
!insertmacro MUI_PAGE_FINISH

; ---------------------------------------------------------------- 卸载界面
UninstPage custom un.DataPageCreate un.DataPageLeave

!define MUI_PAGE_CUSTOMFUNCTION_SHOW un.HideUninstProgressText
!insertmacro MUI_UNPAGE_INSTFILES

!define MUI_FINISHPAGE_TITLE "Nov 已卸载"
!define MUI_FINISHPAGE_TEXT "Nov 已从你的电脑中移除。$\r$\n$\r$\n感谢使用 Nov，期待你的再次使用。"
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "SimpChinese"

; ---------------------------------------------------------------- 变量
Var DesktopShortcut
Var StartMenuShortcut
Var OptionsDialog
Var DesktopCheck
Var StartMenuCheck
Var DataDialog
Var DataCheck
Var DeleteUserData

; ---------------------------------------------------------------- 安装流程
Function .onInit
    StrCpy $DesktopShortcut "1"
    StrCpy $StartMenuShortcut "1"

    IfFileExists "$EXEDIR\app\Nov.exe" payload_ok
    MessageBox MB_ICONSTOP|MB_OK "未找到程序文件（app\Nov.exe）。$\r$\n$\r$\n请先将压缩包完整解压，并保持「InstallNov.exe」与 app 文件夹在同一目录后再运行。"
    Abort
payload_ok:
    ; 安装时用 robocopy 复制 app 目录，NSIS 无法自动统计其体积；动态设置主节大小，让安装目录页显示真实所需空间
    ${GetSize} "$EXEDIR\app" "/S=0K" $0 $1 $2
    SectionSetSize 0 $0
FunctionEnd

Function OptionsPageCreate
    !insertmacro MUI_HEADER_TEXT "安装选项" "选择安装时要创建的快捷方式"
    nsDialogs::Create 1018
    Pop $OptionsDialog
    ${If} $OptionsDialog == error
        Abort
    ${EndIf}

    ${NSD_CreateLabel} 0 0 100% 16u "请选择要创建的快捷方式："
    Pop $0

    ${NSD_CreateCheckbox} 0 24u 100% 14u "创建桌面快捷方式"
    Pop $DesktopCheck
    ${NSD_Check} $DesktopCheck

    ${NSD_CreateCheckbox} 0 46u 100% 14u "创建开始菜单快捷方式（在开始菜单和 Windows 搜索中显示 Nov）"
    Pop $StartMenuCheck
    ${NSD_Check} $StartMenuCheck

    ${NSD_CreateLabel} 0 78u 100% 38u "个人数据（设置、生词本、历史记录与语音缓存）保存在当前用户的应用数据目录中，卸载时可自行选择是否保留。安装位置可在上一步修改。"
    Pop $0

    nsDialogs::Show
FunctionEnd

Function OptionsPageLeave
    ${NSD_GetState} $DesktopCheck $DesktopShortcut
    ${NSD_GetState} $StartMenuCheck $StartMenuShortcut
FunctionEnd

Function HideInstProgressText
    FindWindow $0 "#32770" "" $HWNDPARENT
    StrCmp $0 0 hide_done
    GetDlgItem $1 $0 1006
    StrCmp $1 0 hide_details
    ShowWindow $1 ${SW_HIDE}
hide_details:
    GetDlgItem $1 $0 1016
    StrCmp $1 0 hide_done
    ShowWindow $1 ${SW_HIDE}
hide_done:
FunctionEnd

Section "Nov 程序文件" SecMain
    SectionIn RO
    SetOutPath "$INSTDIR"
    SetOverwrite on

    DetailPrint "正在关闭正在运行的 Nov..."
    nsExec::Exec 'taskkill /IM Nov.exe /F'

    DetailPrint "正在复制程序文件..."
    nsExec::ExecToStack '"$SYSDIR\robocopy.exe" "$EXEDIR\app" "$INSTDIR" /MIR /R:2 /W:1 /NFL /NDL /NJH /NJS /NP'
    Pop $0
    Pop $1
    IntCmp $0 8 copy_failed copy_ok copy_failed

copy_failed:
    MessageBox MB_ICONSTOP|MB_OK "复制程序文件失败（错误码 $0）。$\r$\n$\r$\n请检查磁盘空间或权限后重试。"
    Abort

copy_ok:
    IfFileExists "$INSTDIR\Nov.exe" 0 copy_missing
    Goto copy_done

copy_missing:
    MessageBox MB_ICONSTOP|MB_OK "复制程序文件失败，未找到 Nov.exe。$\r$\n$\r$\n请检查磁盘空间或权限后重试。"
    Abort

copy_done:
    WriteUninstaller "$INSTDIR\uninstall.exe"

    WriteRegStr HKCU "${APP_KEY}" "InstallDir" "$INSTDIR"
    WriteRegStr HKCU "${APP_KEY}" "Version" "${APP_VERSION}"

    ; Windows「设置 → 应用」/ 控制面板中的卸载信息
    WriteRegStr HKCU "${UNINST_KEY}" "DisplayName" "${APP_NAME}"
    WriteRegStr HKCU "${UNINST_KEY}" "DisplayVersion" "${APP_VERSION}"
    WriteRegStr HKCU "${UNINST_KEY}" "Publisher" "${APP_PUBLISHER}"
    WriteRegStr HKCU "${UNINST_KEY}" "DisplayIcon" "$INSTDIR\${APP_EXE},0"
    WriteRegStr HKCU "${UNINST_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${UNINST_KEY}" "UninstallString" "$\"$INSTDIR\uninstall.exe$\""
    WriteRegStr HKCU "${UNINST_KEY}" "QuietUninstallString" "$\"$INSTDIR\uninstall.exe$\" /S"
    WriteRegDWORD HKCU "${UNINST_KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${UNINST_KEY}" "NoRepair" 1
    ${GetSize} "$INSTDIR" "/S=0K" $0 $1 $2
    IntFmt $0 "0x%08X" $0
    WriteRegDWORD HKCU "${UNINST_KEY}" "EstimatedSize" "$0"

    ; 让 Win+R / 应用搜索可以直接找到 Nov.exe
    WriteRegStr HKCU "${APP_PATH_KEY}" "" "$INSTDIR\${APP_EXE}"
    WriteRegStr HKCU "${APP_PATH_KEY}" "Path" "$INSTDIR"
SectionEnd

Section "快捷方式"
    ${If} $DesktopShortcut == "1"
        CreateShortcut "$DESKTOP\Nov.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0 SW_SHOWNORMAL "" "Nov"
    ${EndIf}
    ${If} $StartMenuShortcut == "1"
        CreateShortcut "$SMPROGRAMS\Nov.lnk" "$INSTDIR\${APP_EXE}" "" "$INSTDIR\${APP_EXE}" 0 SW_SHOWNORMAL "" "Nov"
        CreateShortcut "$SMPROGRAMS\卸载 Nov.lnk" "$INSTDIR\uninstall.exe" "" "$INSTDIR\uninstall.exe" 0 SW_SHOWNORMAL "" "卸载 Nov"
    ${EndIf}

    ; 应用内自动更新时由更新器设置 NOV_UPDATE_RELAUNCH=1，静默安装完成后自动重启 Nov
    ReadEnvStr $0 "NOV_UPDATE_RELAUNCH"
    ${If} $0 == "1"
        ExecShell "open" "$INSTDIR\Nov.exe"
    ${EndIf}
SectionEnd

; ---------------------------------------------------------------- 卸载流程
Function un.onInit
    StrCpy $DeleteUserData "0"
FunctionEnd

Function un.DataPageCreate
    !insertmacro MUI_HEADER_TEXT "卸载 Nov ${APP_VERSION}" "确认卸载并选择是否保留个人数据"
    nsDialogs::Create 1018
    Pop $DataDialog
    ${If} $DataDialog == error
        Abort
    ${EndIf}

    ${NSD_CreateLabel} 0 0 100% 16u "Nov 的程序文件、快捷方式与卸载入口将被移除。"
    Pop $0

    ${NSD_CreateCheckbox} 0 28u 100% 14u "同时删除个人数据（设置、生词本、历史记录与语音缓存）"
    Pop $DataCheck

    ${NSD_CreateLabel} 0 56u 100% 36u "个人数据保存在当前用户的应用数据目录中，不勾选将完整保留，下次安装 Nov 后可以继续使用。"
    Pop $0

    GetDlgItem $0 $HWNDPARENT 1
    SendMessage $0 ${WM_SETTEXT} 0 "STR:卸载"

    nsDialogs::Show
FunctionEnd

Function un.DataPageLeave
    ${NSD_GetState} $DataCheck $DeleteUserData
FunctionEnd

Function un.HideUninstProgressText
    FindWindow $0 "#32770" "" $HWNDPARENT
    StrCmp $0 0 unhide_done
    GetDlgItem $1 $0 1006
    StrCmp $1 0 unhide_details
    ShowWindow $1 ${SW_HIDE}
unhide_details:
    GetDlgItem $1 $0 1016
    StrCmp $1 0 unhide_done
    ShowWindow $1 ${SW_HIDE}
unhide_done:
FunctionEnd

Section "Uninstall"
    nsExec::Exec 'taskkill /IM Nov.exe /F'

    Delete "$DESKTOP\Nov.lnk"
    Delete "$SMPROGRAMS\Nov.lnk"
    Delete "$SMPROGRAMS\卸载 Nov.lnk"
    RMDir /r "$SMPROGRAMS\Nov"

    DeleteRegKey HKCU "${UNINST_KEY}"
    DeleteRegKey HKCU "${APP_KEY}"
    DeleteRegKey HKCU "${APP_PATH_KEY}"

    ${If} $DeleteUserData == "1"
        RMDir /r "$APPDATA\Nov"
    ${EndIf}

    RMDir /r "$INSTDIR"
SectionEnd
