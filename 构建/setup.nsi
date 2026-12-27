Unicode true
ManifestSupportedOS all
RequestExecutionLevel user
SetCompressor /SOLID lzma
SetCompressorDictSize 16
CRCCheck force
Name "拾文"
OutFile "Shiwen-x64.exe"
InstallDir "$LOCALAPPDATA\Shiwen"
BrandingText "拾文  @VERSION@   ·   公众号历史文章"
VIProductVersion "@VERSION@.0"
VIAddVersionKey "ProductName" "拾文"
VIAddVersionKey "FileDescription" "拾文 Windows x64 安装程序"
VIAddVersionKey "LegalCopyright" "拾文 · 第三方组件许可随软件附带"
VIAddVersionKey "FileVersion" "@VERSION@"
VIAddVersionKey "ProductVersion" "@VERSION@"

!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "LogicLib.nsh"
!include "x64.nsh"
!include "WinVer.nsh"
!define ARP "Software\Microsoft\Windows\CurrentVersion\Uninstall\ShiwenDesktop"
!define MUI_ICON "app\程序\mark.ico"
!define MUI_UNICON "app\程序\mark.ico"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "安装拾文"
!define MUI_WELCOMEPAGE_TEXT "按公众号整理历史文章，离线筛选、导出，并通过 MCP 连接其他工具。$\r$\n$\r$\n将为当前 Windows 用户安装到 $INSTDIR，并创建快捷方式。无需另装 Python。$\r$\n$\r$\n已有文库会保留。升级前请先备份，在拾文帮助中退出本地服务，并关闭 MCP 连接。$\r$\n$\r$\n拾文为非官方客户端，联网查询须自行扫码授权。"
!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN "$INSTDIR\拾文.exe"
!define MUI_FINISHPAGE_RUN_TEXT "打开拾文"
!define MUI_FINISHPAGE_TEXT "安装完成。可从桌面或开始菜单打开拾文。$\r$\n$\r$\n要连接其他工具，请点击拾文右上角的问号，选择“MCP 配置”。"
!insertmacro MUI_PAGE_FINISH
!define MUI_UNCONFIRMPAGE_TEXT_TOP "卸载前，请先在拾文帮助中退出本地服务，并关闭 MCP 连接。卸载会保留数据文件夹中的文库、笔记和导出文件。"
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "SimpChinese"
Var NoIntegration

!macro CheckRunning
  IfFileExists "$INSTDIR\runtime\python313.dll" 0 doneChecking
  ClearErrors
  FileOpen $1 "$INSTDIR\runtime\python313.dll" a
  IfErrors stillOpen
  FileClose $1
  Goto doneChecking
stillOpen:
  MessageBox MB_OK|MB_ICONEXCLAMATION "无法更新运行库。请从拾文帮助中退出本地服务，关闭 MCP 连接后重试。" /SD IDOK
  SetErrorLevel 2
  Abort
doneChecking:
!macroend

Function .onInit
  ${IfNot} ${IsNativeAMD64}
    MessageBox MB_OK|MB_ICONSTOP "需要 Windows 10 或 11 的 x64 电脑。" /SD IDOK
    SetErrorLevel 3
    Abort
  ${EndIf}
  ${IfNot} ${AtLeastWin10}
    MessageBox MB_OK|MB_ICONSTOP "需要 Windows 10 或 11。" /SD IDOK
    SetErrorLevel 3
    Abort
  ${EndIf}
  SetShellVarContext current
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} $0 "/NOINTEGRATION" $1
  IfErrors normal
  StrCpy $NoIntegration 1
  Goto ready
normal:
  StrCpy $INSTDIR "$LOCALAPPDATA\Shiwen"
ready:
  !insertmacro CheckRunning
FunctionEnd

Section "拾文" Main
  SetOverwrite on
  SetOutPath "$INSTDIR"
  !include "files.nsh"
  SetOutPath "$INSTDIR"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  StrCmp $NoIntegration 1 done
  CreateDirectory "$SMPROGRAMS\拾文"
  CreateShortcut "$SMPROGRAMS\拾文\拾文.lnk" "$INSTDIR\拾文.exe"
  CreateShortcut "$SMPROGRAMS\拾文\使用说明.lnk" "$INSTDIR\使用说明.txt"
  CreateShortcut "$SMPROGRAMS\拾文\MCP接入说明.lnk" "$INSTDIR\MCP接入说明.txt"
  CreateShortcut "$DESKTOP\拾文.lnk" "$INSTDIR\拾文.exe"
  WriteRegStr HKCU "${ARP}" "DisplayName" "拾文"
  WriteRegStr HKCU "${ARP}" "DisplayVersion" "@VERSION@"
  WriteRegStr HKCU "${ARP}" "Publisher" "拾文"
  WriteRegStr HKCU "${ARP}" "InstallLocation" "$INSTDIR"
  WriteRegStr HKCU "${ARP}" "DisplayIcon" "$INSTDIR\拾文.exe"
  WriteRegStr HKCU "${ARP}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${ARP}" "EstimatedSize" @SIZE@
  WriteRegDWORD HKCU "${ARP}" "NoModify" 1
  WriteRegDWORD HKCU "${ARP}" "NoRepair" 1
done:
SectionEnd

Function un.onInit
  SetShellVarContext current
  !insertmacro CheckRunning
FunctionEnd

Section "Uninstall"
  ReadRegStr $0 HKCU "${ARP}" "InstallLocation"
  StrCmp $0 "$INSTDIR" 0 skipIntegration
  Delete "$DESKTOP\拾文.lnk"
  Delete "$SMPROGRAMS\拾文\拾文.lnk"
  Delete "$SMPROGRAMS\拾文\使用说明.lnk"
  Delete "$SMPROGRAMS\拾文\MCP接入说明.lnk"
  RMDir "$SMPROGRAMS\拾文"
  DeleteRegKey HKCU "${ARP}"
skipIntegration:
  !include "remove.nsh"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
