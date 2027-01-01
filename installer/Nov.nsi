; Nov 安装 / 卸载程序（NSIS Modern UI 2）
; 构建时可通过 /D 覆盖以下变量：
;   makensis /DAPP_VERSION=0.16.7 /DSRC_ROOT="C:\path\to\Nov" /DOUT_FILE="...\InstallNov.exe" installer\Nov.nsi

Unicode true

!ifndef APP_VERSION
  !define APP_VERSION "0.16.7"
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

!define MUI_CUSTOMFUNCTION_ABORT OnUserAbortCheck
!define MUI_ICON "${APP_ICON}"
!define MUI_UNICON "${APP_ICON}"

; ---------------------------------------------------------------- 安装界面
!define MUI_WELCOMEPAGE_TITLE "$(LANG_WELCOME_TITLE)"
!define MUI_WELCOMEPAGE_TEXT "$(LANG_WELCOME_TEXT)"
!define MUI_PAGE_CUSTOMFUNCTION_SHOW WelcomePageShow
!insertmacro MUI_PAGE_WELCOME

!define MUI_DIRECTORYPAGE_TEXT_TOP "$(LANG_DIR_TOP)"
!define MUI_DIRECTORYPAGE_TEXT_DESTINATION "$(LANG_DIR_DEST)"
!insertmacro MUI_PAGE_DIRECTORY

Page custom OptionsPageCreate OptionsPageLeave

!define MUI_PAGE_CUSTOMFUNCTION_SHOW HideInstProgressText
!insertmacro MUI_PAGE_INSTFILES

!define MUI_FINISHPAGE_TITLE "$(LANG_FINISH_TITLE)"
!define MUI_FINISHPAGE_TEXT "$(LANG_FINISH_TEXT)"
!define MUI_FINISHPAGE_RUN "$INSTDIR\${APP_EXE}"
!define MUI_FINISHPAGE_RUN_TEXT "$(LANG_FINISH_RUN)"
!insertmacro MUI_PAGE_FINISH

; ---------------------------------------------------------------- 卸载界面
UninstPage custom un.DataPageCreate un.DataPageLeave

!define MUI_PAGE_CUSTOMFUNCTION_SHOW un.HideUninstProgressText
!insertmacro MUI_UNPAGE_INSTFILES

!define MUI_FINISHPAGE_TITLE "$(LANG_UNINST_FINISH_TITLE)"
!define MUI_FINISHPAGE_TEXT "$(LANG_UNINST_FINISH_TEXT)"
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "SimpChinese"
!insertmacro MUI_LANGUAGE "English"

; ---------------------------------------------------------------- 多语言文案
LangString LANG_WELCOME_TITLE ${LANG_SIMPCHINESE} "欢迎安装 Nov ${APP_VERSION}"
LangString LANG_WELCOME_TITLE ${LANG_ENGLISH} "Welcome to Nov ${APP_VERSION} Setup"
LangString LANG_WELCOME_TEXT ${LANG_SIMPCHINESE} "Nov（十一月）是一款面向中文用户的 Windows 英语学习与中英互译工具。$\r$\n$\r$\n选中任意文字即可呼出弹窗，快速翻译、查词与朗读；翻译句子后还会给出句中的固定短语与重点结构。$\r$\n$\r$\n点击「下一步」继续。你可以选择安装位置，以及是否创建桌面和开始菜单快捷方式。$\r$\n$\r$\n提示：请保持安装包中的 app 文件夹与本安装程序位于同一目录。"
LangString LANG_WELCOME_TEXT ${LANG_ENGLISH} "Nov is a Windows tool for Chinese users learning English and translating between Chinese and English.$\r$\n$\r$\nSelect text in any app to translate, look up words, and hear pronunciation. Sentence translations include key phrases and grammar notes.$\r$\n$\r$\nClick Next to continue. You can choose the install folder and shortcuts.$\r$\n$\r$\nNote: keep the app folder and this installer in the same directory."

LangString LANG_ABORT_CONFIRM ${LANG_SIMPCHINESE} "确定要退出 Nov 安装程序吗？"
LangString LANG_ABORT_CONFIRM ${LANG_ENGLISH} "Are you sure you want to quit Nov Setup?"

LangString LANG_DIR_TOP ${LANG_SIMPCHINESE} "请选择 Nov 的安装位置，然后点击「下一步」。"
LangString LANG_DIR_TOP ${LANG_ENGLISH} "Choose the install location for Nov, then click Next."
LangString LANG_DIR_DEST ${LANG_SIMPCHINESE} "安装位置："
LangString LANG_DIR_DEST ${LANG_ENGLISH} "Install location:"

LangString LANG_OPTIONS_HEADER_TITLE ${LANG_SIMPCHINESE} "安装选项"
LangString LANG_OPTIONS_HEADER_TITLE ${LANG_ENGLISH} "Install Options"
LangString LANG_OPTIONS_HEADER_SUBTITLE ${LANG_SIMPCHINESE} "选择安装时要创建的快捷方式"
LangString LANG_OPTIONS_HEADER_SUBTITLE ${LANG_ENGLISH} "Choose which shortcuts to create"
LangString LANG_OPTIONS_LABEL ${LANG_SIMPCHINESE} "请选择要创建的快捷方式："
LangString LANG_OPTIONS_LABEL ${LANG_ENGLISH} "Select the shortcuts to create:"
LangString LANG_OPTIONS_DESKTOP ${LANG_SIMPCHINESE} "创建桌面快捷方式"
LangString LANG_OPTIONS_DESKTOP ${LANG_ENGLISH} "Create a desktop shortcut"
LangString LANG_OPTIONS_STARTMENU ${LANG_SIMPCHINESE} "创建开始菜单快捷方式（在开始菜单和 Windows 搜索中显示 Nov）"
LangString LANG_OPTIONS_STARTMENU ${LANG_ENGLISH} "Create a Start Menu shortcut (shows Nov in Start Menu and Windows Search)"
LangString LANG_OPTIONS_NOTE ${LANG_SIMPCHINESE} "个人数据（设置、历史记录与语音缓存）保存在当前用户的应用数据目录中，卸载时可自行选择是否保留。安装位置可在上一步修改。"
LangString LANG_OPTIONS_NOTE ${LANG_ENGLISH} "Personal data (settings, history, and voice cache) is stored in your user data folder and can be kept or removed when uninstalling. You can change the install location on the previous page."

LangString LANG_MSG_NO_PAYLOAD ${LANG_SIMPCHINESE} "未找到程序文件（app\Nov.exe）。$\r$\n$\r$\n请先将压缩包完整解压，并保持「InstallNov.exe」与 app 文件夹在同一目录后再运行。"
LangString LANG_MSG_NO_PAYLOAD ${LANG_ENGLISH} "Program files (app\Nov.exe) were not found.$\r$\n$\r$\nPlease extract the whole zip first and keep InstallNov.exe and the app folder in the same directory."
LangString LANG_COPY_FAIL ${LANG_SIMPCHINESE} "复制程序文件失败。$\r$\n$\r$\n请检查磁盘空间或权限后重试。"
LangString LANG_COPY_FAIL ${LANG_ENGLISH} "Failed to copy program files.$\r$\n$\r$\nPlease check disk space and permissions, then try again."
LangString LANG_COPY_MISSING ${LANG_SIMPCHINESE} "复制程序文件失败，未找到 Nov.exe。$\r$\n$\r$\n请检查磁盘空间或权限后重试。"
LangString LANG_COPY_MISSING ${LANG_ENGLISH} "Failed to copy program files: Nov.exe was not found.$\r$\n$\r$\nPlease check disk space and permissions, then try again."
LangString LANG_DETAIL_KILL ${LANG_SIMPCHINESE} "正在关闭正在运行的 Nov..."
LangString LANG_DETAIL_KILL ${LANG_ENGLISH} "Closing running Nov..."
LangString LANG_DETAIL_COPY ${LANG_SIMPCHINESE} "正在复制程序文件..."
LangString LANG_DETAIL_COPY ${LANG_ENGLISH} "Copying program files..."

LangString LANG_FINISH_TITLE ${LANG_SIMPCHINESE} "Nov ${APP_VERSION} 安装完成"
LangString LANG_FINISH_TITLE ${LANG_ENGLISH} "Nov ${APP_VERSION} installed"
LangString LANG_FINISH_TEXT ${LANG_SIMPCHINESE} "Nov 已成功安装到你的电脑。$\r$\n$\r$\n启动后 Nov 不会弹出主界面，只在右下角系统托盘显示一个小图标：在任意应用中选中文字即可弹出翻译、查阅、朗读、复制与搜索工具条；左键点击托盘图标可直接打开设置窗口，右键可打开菜单（检查更新、退出等）。$\r$\n$\r$\n如需卸载，可在开始菜单中运行「卸载 Nov」，或在 Windows「设置 → 应用」中找到 Nov 进行卸载。"
LangString LANG_FINISH_TEXT ${LANG_ENGLISH} "Nov has been installed on your computer.$\r$\n$\r$\nNov runs without a main window and only shows a small icon in the system tray: select text in any app to bring up the translation, lookup, pronunciation, copy, and search toolbar. Left-click the tray icon to open settings; right-click to open the menu for update checks, quitting, and more.$\r$\n$\r$\nTo uninstall, run $\"Uninstall Nov$\" from the Start Menu, or find Nov in Windows Settings > Apps."
LangString LANG_FINISH_RUN ${LANG_SIMPCHINESE} "立即运行 Nov"
LangString LANG_FINISH_RUN ${LANG_ENGLISH} "Launch Nov now"

LangString LANG_UNINST_HEADER_TITLE ${LANG_SIMPCHINESE} "卸载 Nov ${APP_VERSION}"
LangString LANG_UNINST_HEADER_TITLE ${LANG_ENGLISH} "Uninstall Nov ${APP_VERSION}"
LangString LANG_UNINST_HEADER_SUBTITLE ${LANG_SIMPCHINESE} "确认卸载并选择是否保留个人数据"
LangString LANG_UNINST_HEADER_SUBTITLE ${LANG_ENGLISH} "Confirm removal and choose whether to keep personal data"
LangString LANG_UNINST_LABEL ${LANG_SIMPCHINESE} "Nov 的程序文件、快捷方式与卸载入口将被移除。"
LangString LANG_UNINST_LABEL ${LANG_ENGLISH} "Nov's program files, shortcuts, and uninstall entry will be removed."
LangString LANG_UNINST_DELETE_DATA ${LANG_SIMPCHINESE} "同时删除个人数据（设置、历史记录与语音缓存）"
LangString LANG_UNINST_DELETE_DATA ${LANG_ENGLISH} "Also delete personal data (settings, history, and voice cache)"
LangString LANG_UNINST_NOTE ${LANG_SIMPCHINESE} "个人数据保存在当前用户的应用数据目录中，不勾选将完整保留，下次安装 Nov 后可以继续使用。"
LangString LANG_UNINST_NOTE ${LANG_ENGLISH} "Personal data is stored in your user data folder. If left unchecked, it will be kept for the next installation of Nov."
LangString LANG_UNINST_BTN ${LANG_SIMPCHINESE} "卸载"
LangString LANG_UNINST_BTN ${LANG_ENGLISH} "Uninstall"
LangString LANG_UNINST_FINISH_TITLE ${LANG_SIMPCHINESE} "Nov 已卸载"
LangString LANG_UNINST_FINISH_TITLE ${LANG_ENGLISH} "Nov has been uninstalled"
LangString LANG_UNINST_FINISH_TEXT ${LANG_SIMPCHINESE} "Nov 已从你的电脑中移除。$\r$\n$\r$\n感谢使用 Nov，期待你的再次使用。"
LangString LANG_UNINST_FINISH_TEXT ${LANG_ENGLISH} "Nov has been removed from your computer.$\r$\n$\r$\nThank you for using Nov. We hope to see you again."
LangString LANG_UNINSTALL_SHORTCUT_NAME ${LANG_SIMPCHINESE} "卸载 Nov"
LangString LANG_UNINSTALL_SHORTCUT_NAME ${LANG_ENGLISH} "Uninstall Nov"

; ---------------------------------------------------------------- 变量
Var DesktopShortcut
Var StartMenuShortcut
Var LangSwitch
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
    StrCpy $LangSwitch "0"

    ; 读取 /LANG= 参数，安装界面默认中文（按钮可切换英文）
    StrCpy $0 ""
    ${GetOptions} $CMDLINE "/LANG=" $0
    ${If} $0 != "1033"
        StrCpy $0 "2052"
    ${EndIf}
    StrCpy $LANGUAGE $0
    WriteRegStr HKCU "${APP_KEY}" "InstallerLanguage" "$LANGUAGE"

    IfFileExists "$EXEDIR\app\Nov.exe" payload_ok
    MessageBox MB_ICONSTOP|MB_OK "$(LANG_MSG_NO_PAYLOAD)"
    Abort
payload_ok:
    ; 安装时用 robocopy 复制 app 目录，NSIS 无法自动统计其体积；动态设置主节大小，让安装目录页显示真实所需空间
    ${GetSize} "$EXEDIR\app" "/S=0K" $0 $1 $2
    SectionSetSize 0 $0
FunctionEnd

Function WelcomePageShow
    ${If} $LANGUAGE == 1033
        StrCpy $R0 "中文"
    ${Else}
        StrCpy $R0 "English"
    ${EndIf}
    ${NSD_CreateButton} 255u 176u 60u 14u "$R0"
    Pop $0
    ${NSD_OnClick} $0 WelcomeLangClick
FunctionEnd

Function WelcomeLangClick
    ; 切换界面语言：以新语言重新启动安装程序，保持所有内置页面文案一致
    ${If} $LANGUAGE == 1033
        StrCpy $R0 "2052"
    ${Else}
        StrCpy $R0 "1033"
    ${EndIf}
    WriteRegStr HKCU "${APP_KEY}" "InstallerLanguage" "$R0"
    StrCpy $LangSwitch "1"
    Exec '"$EXEPATH" /LANG=$R0 /D=$INSTDIR'
    SendMessage $HWNDPARENT ${WM_CLOSE} 0 0
FunctionEnd

Function OnUserAbortCheck
    ; 切换语言时直接关闭旧窗口，其余情况保留退出确认
    ${If} $LangSwitch == "1"
        Return
    ${EndIf}
    MessageBox MB_YESNO|MB_ICONEXCLAMATION|MB_DEFBUTTON2 "$(LANG_ABORT_CONFIRM)" IDYES +2
    Abort
FunctionEnd

Function OptionsPageCreate
    !insertmacro MUI_HEADER_TEXT "$(LANG_OPTIONS_HEADER_TITLE)" "$(LANG_OPTIONS_HEADER_SUBTITLE)"
    nsDialogs::Create 1018
    Pop $OptionsDialog
    ${If} $OptionsDialog == error
        Abort
    ${EndIf}

    ${NSD_CreateLabel} 0 0 100% 16u "$(LANG_OPTIONS_LABEL)"
    Pop $0

    ${NSD_CreateCheckbox} 0 24u 100% 14u "$(LANG_OPTIONS_DESKTOP)"
    Pop $DesktopCheck
    ${NSD_Check} $DesktopCheck

    ${NSD_CreateCheckbox} 0 46u 100% 14u "$(LANG_OPTIONS_STARTMENU)"
    Pop $StartMenuCheck
    ${NSD_Check} $StartMenuCheck

    ${NSD_CreateLabel} 0 78u 100% 38u "$(LANG_OPTIONS_NOTE)"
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

    DetailPrint "$(LANG_DETAIL_KILL)"
    nsExec::Exec 'taskkill /IM Nov.exe /F'

    DetailPrint "$(LANG_DETAIL_COPY)"
    nsExec::ExecToStack '"$SYSDIR\robocopy.exe" "$EXEDIR\app" "$INSTDIR" /MIR /R:2 /W:1 /NFL /NDL /NJH /NJS /NP'
    Pop $0
    Pop $1
    IntCmp $0 8 copy_failed copy_ok copy_failed

copy_failed:
    MessageBox MB_ICONSTOP|MB_OK "$(LANG_COPY_FAIL)"
    Abort

copy_ok:
    IfFileExists "$INSTDIR\Nov.exe" 0 copy_missing
    Goto copy_done

copy_missing:
    MessageBox MB_ICONSTOP|MB_OK "$(LANG_COPY_MISSING)"
    Abort

copy_done:
    WriteUninstaller "$INSTDIR\uninstall.exe"

    WriteRegStr HKCU "${APP_KEY}" "InstallDir" "$INSTDIR"
    WriteRegStr HKCU "${APP_KEY}" "Version" "${APP_VERSION}"
    WriteRegStr HKCU "${APP_KEY}" "InstallerLanguage" "$LANGUAGE"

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
        CreateShortcut "$SMPROGRAMS\$(LANG_UNINSTALL_SHORTCUT_NAME).lnk" "$INSTDIR\uninstall.exe" "" "$INSTDIR\uninstall.exe" 0 SW_SHOWNORMAL "" "$(LANG_UNINSTALL_SHORTCUT_NAME)"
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

    ; 读取 /LANG= 参数，卸载界面默认中文（按钮可切换英文）
    StrCpy $0 ""
    ${GetOptions} $CMDLINE "/LANG=" $0
    ${If} $0 != "1033"
        StrCpy $0 "2052"
    ${EndIf}
    StrCpy $LANGUAGE $0
FunctionEnd

Function un.DataPageCreate
    !insertmacro MUI_HEADER_TEXT "$(LANG_UNINST_HEADER_TITLE)" "$(LANG_UNINST_HEADER_SUBTITLE)"
    nsDialogs::Create 1018
    Pop $DataDialog
    ${If} $DataDialog == error
        Abort
    ${EndIf}

    ${NSD_CreateLabel} 0 0 100% 16u "$(LANG_UNINST_LABEL)"
    Pop $0

    ${NSD_CreateCheckbox} 0 28u 100% 14u "$(LANG_UNINST_DELETE_DATA)"
    Pop $DataCheck

    ${NSD_CreateLabel} 0 56u 100% 36u "$(LANG_UNINST_NOTE)"
    Pop $0

    ${If} $LANGUAGE == 1033
        StrCpy $R0 "中文"
    ${Else}
        StrCpy $R0 "English"
    ${EndIf}
    ${NSD_CreateButton} 235u 94u 60u 14u "$R0"
    Pop $0
    ${NSD_OnClick} $0 un.UninstLangClick

    GetDlgItem $0 $HWNDPARENT 1
    SendMessage $0 ${WM_SETTEXT} 0 "STR:$(LANG_UNINST_BTN)"

    nsDialogs::Show
FunctionEnd

Function un.UninstLangClick
    ; 切换卸载界面语言：以新语言重新启动卸载程序
    ${If} $LANGUAGE == 1033
        StrCpy $R0 "2052"
    ${Else}
        StrCpy $R0 "1033"
    ${EndIf}
    Exec '"$EXEPATH" /LANG=$R0'
    SendMessage $HWNDPARENT ${WM_CLOSE} 0 0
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
    Delete "$SMPROGRAMS\Uninstall Nov.lnk"
    RMDir /r "$SMPROGRAMS\Nov"

    DeleteRegKey HKCU "${UNINST_KEY}"
    DeleteRegKey HKCU "${APP_KEY}"
    DeleteRegKey HKCU "${APP_PATH_KEY}"
    ; 移除开机自启项及系统启动管理中的启用状态
    DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Run" "Nov"
    DeleteRegValue HKCU "Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run" "Nov"

    ${If} $DeleteUserData == "1"
        RMDir /r "$APPDATA\Nov"
    ${EndIf}

    RMDir /r "$INSTDIR"
SectionEnd
