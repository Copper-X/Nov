# -*- coding: utf-8 -*-
"""界面语言：以简体中文原文为键，支持简体中文 / English 两种界面语言。"""

from __future__ import annotations

from .languages import mainstream_languages

DEFAULT_UI_LANGUAGE = "zh-CN"

UI_LANGUAGES: list[tuple[str, str]] = [(lang.code, lang.label) for lang in mainstream_languages()]

_UI_CODES = {code for code, _label in UI_LANGUAGES}

_current = DEFAULT_UI_LANGUAGE

# 译文键为简体中文原文；运行时若缺少译文则回退到中文原文。
_TRANSLATIONS: dict[str, dict[str, str]] = {
    # ------------------------------------------------------------------ English
    "en": {
        # app / tray
        "Nov 正在后台运行": "Nov is running in the background",
        "在任意应用中拖选文字，即可弹出翻译、查阅、朗读等工具。": "Select text in any app to bring up translation, dictionary, and read-aloud tools.",
        "Nov · 划词助手": "Nov · Selection Assistant",
        "打开 Nov": "Open Nov",
        "开启划词弹窗": "Enable selection popup",
        "设置…": "Settings…",
        "退出 Nov": "Quit Nov",
        "Nov 已最小化到系统托盘": "Nov was minimized to the system tray",
        "划词功能仍在后台运行。右键托盘图标可退出，左键单击可重新打开主界面。": "Text selection is still active in the background. Right-click the tray icon to quit; click it to reopen the window.",
        "Nov：划词服务启动失败": "Nov: Selection service failed to start",
        "划词服务启动失败：{message}": "Selection service failed to start: {message}",
        # main window
        "最小化": "Minimize",
        "关闭": "Close",
        "十一月 · 划词助手": "Selection Assistant",
        "十一月": "November",
        "工作台": "Workspace",
        "概览": "Overview",
        "设置": "Settings",
        "划词弹窗已开启": "Selection popup is on",
        "拖选文字即可呼出": "Select text to open it",
        "划词服务异常": "Selection service error",
        "划词弹窗已关闭": "Selection popup is off",
        "可在概览或设置中开启": "Enable it in Overview or Settings",
        # actions
        "翻译": "Translate",
        "查阅": "Lookup",
        "朗读": "Read",
        "复制": "Copy",
        "搜索": "Search",
        "划词": "Selection",
        "复制译文": "Copy translation",
        "停止": "Stop",
        "查词": "Look up",
        "导出": "Export",
        "删除": "Delete",
        "可选": "Optional",
        "重试": "Retry",
        "去翻译": "Translate",
        "查询": "Look up",
        # home
        "刚刚": "Just now",
        "{n} 分钟前": "{n} min ago",
        "{n} 小时前": "{n} hr ago",
        "选中文字，翻译与查词一步到位。": "Select text to translate and look up words in one step.",
        "NOV  ·  十一月  ·  划词助手": "NOV  ·  NOVEMBER  ·  SELECTION ASSISTANT",
        "NOV  ·  十一月": "NOV  ·  NOVEMBER",
        "选中即得，翻译与查词就在指尖": "Translate & look up in one step",
        "在任意应用中拖选文字，Nov 会安静地出现在你身旁。": "Select text in any app, and Nov quietly appears beside you.",
        "开启 / 关闭划词弹窗": "Toggle selection popup",
        "按 Esc 可随时关闭弹窗": "Press Esc to close anytime",
        "今日划词": "Today's selections",
        "累计划词": "Total selections",
        "最近划词": "Recent selections",
        "清空记录": "Clear",
        "清空最近划词记录（不影响统计数据）": "Clear recent selections (statistics unaffected)",
        "使用小贴士": "Tips",
        "拖选文字即可自动弹出工具条，不会打断当前应用。": "Select text to bring up the toolbar without interrupting your app.",
        "翻译默认译成目标语言，随时可在「设置」中更换。": "Translation defaults to your target language; change it anytime in Settings.",
        "词典支持英美音标发音、双语例句与网络释义。": "Dictionary includes UK/US pronunciation, bilingual examples, and web definitions.",
        "还没有划词记录": "No selections yet",
        "在任意窗口拖选一段文字，Nov 就会出现在你身旁。": "Select any text in any window and Nov will appear beside you.",
        "复制测试句试试": "Copy a test sentence",
        "已复制测试句，粘贴到任意输入框后拖选试试": "Test sentence copied — paste it anywhere and try selecting it",
        "打开开关即可继续使用": "Turn the switch on to continue",
        "未识别": "Unknown",
        "未识别语言": "Unknown language",
        "词典": "Dictionary",
        "正在查询词典…": "Looking up in dictionary…",
        "词典释义": "Dictionary definitions",
        "词典查询失败，请点击上方「查词」重试。": "Dictionary lookup failed. Click Look up above to retry.",
        "英 /{ipa}/": "UK /{ipa}/",
        "美 /{ipa}/": "US /{ipa}/",
        "词典暂未收录该词条。": "This entry is not in the dictionary yet.",
        "释义": "Definitions",
        "例句": "Examples",
        "网络释义": "Web definitions",
        "CSV 文件 (*.csv)": "CSV files (*.csv)",
        # storage
        "语言": "Language",
        # settings
        "按你的习惯调整翻译、弹窗与朗读行为。": "Customize translation, popup, and read-aloud behavior to your liking.",
        "修改自动保存": "Changes saved automatically",
        # update
        "软件更新": "Software update",
        "当前版本 v{version}。启动时会自动检查更新，并在后台下载新版本。": "Current version v{version}. Checks for updates on startup and downloads new versions in the background.",
        "检查更新": "Check for updates",
        "正在检查更新…": "Checking for updates…",
        "尚未配置更新地址": "Update source is not configured",
        "已是最新版本": "You are using the latest version",
        "检查更新失败：{error}": "Update check failed: {error}",
        "发现新版本 v{version}，正在后台下载…": "New version v{version} found, downloading in the background…",
        "发现新版本 v{version}，正在下载… {percent}%": "New version v{version} found, downloading… {percent}%",
        "下载更新失败：{error}": "Update download failed: {error}",
        "发现新版本": "New version available",
        "新版本 v{version} 已下载完成，是否立即更新并重启 Nov？": "New version v{version} has been downloaded. Update now and restart Nov?",
        "立即更新": "Update now",
        "稍后": "Later",
        "正在安装更新，Nov 将自动重启…": "Installing update, Nov will restart automatically…",
        "已打开发布页面，请手动下载最新版本。": "Release page opened. Please download the latest version manually.",
        "无法启动更新程序：{error}": "Unable to start update installer: {error}",
        "语言偏好": "Language preferences",
        "界面语言": "Interface language",
        "选择 Nov 界面使用的语言，修改后立即生效。": "Choose the language used by the Nov interface. Changes apply immediately.",
        "第一语言（母语）": "First language (native)",
        "第二语言": "Second language",
        "当框选的文字已经是你的第一语言时，自动翻译为第二语言。": "When the selected text is already in your first language, translate it into your second language.",
        "划词与弹窗": "Selection & popup",
        "在任意应用中拖选文字后，自动在文字旁弹出工具条。": "After you select text in any app, a toolbar appears automatically beside it.",
        "关闭主窗口时最小化到系统托盘": "Minimize to system tray when closing the window",
        "关闭后 Nov 继续在后台运行；关闭此选项后，点击关闭按钮将直接退出程序。": "Nov keeps running in the background. Turn this off to quit the app when you close the window.",
        "开机自动启动": "Launch at startup",
        "登录 Windows 后自动在后台启动 Nov，无需手动打开。": "Start Nov in the background after signing in to Windows.",
        "Esc 关闭弹窗": "Esc closes popup",
        "不抢焦点，选中不丢失": "Keeps focus & selection",
        "原剪贴板无损还原": "Clipboard restored intact",
        "在线自然语音": "Natural online voices",
        "使用微软 Edge 神经网络语音，音质更自然（需要联网）；关闭后使用 Windows 离线语音。": "Uses Microsoft Edge neural voices for more natural sound (requires internet). When off, uses Windows offline speech.",
        "朗读语速": "Reading speed",
        "调整朗读选中文字与译文时的语速，范围 0.75× – 1.50×。": "Adjust the speed for reading selected text and translations (0.75×–1.50×).",
        "AI 增强翻译": "AI-enhanced translation",
        "支持 OpenAI 兼容接口（DeepSeek、通义千问、Kimi、Ollama 等）。配置后优先使用大模型翻译，失败时自动回退到内置免费翻译。": "Supports OpenAI-compatible APIs (DeepSeek, Qwen, Kimi, Ollama, etc.). When configured, LLM translation is tried first and falls back to the built-in free translator on failure.",
        "sk-…（本地模型可留空）": "sk-… (leave blank for local models)",
        "deepseek-chat（或 qwen-plus 等）": "deepseek-chat (or qwen-plus, etc.)",
        "接口地址": "Base URL",
        "模型名称": "Model name",
        "提示：接口地址与模型名称都填写后才会启用；配置不完整或调用失败时，自动使用内置免费翻译。": "Note: enabled only when both Base URL and Model name are filled in. Incomplete config or failed calls fall back to the built-in free translator.",
        "设置开机自启失败：{error}": "Failed to enable launch at startup: {error}",
        "已开启开机自动启动": "Launch at startup enabled",
        "已关闭开机自动启动": "Launch at startup disabled",
        "仅支持 Windows": "Windows only",
        # theme
        "界面主题": "Interface theme",
        "选择 Nov 的界面与小弹窗主题，修改后立即生效。": "Choose the theme for the Nov window and selection popup. Changes apply immediately.",
        "浅色": "Light",
        "深色": "Night",
        "暖色": "Warm",
        "明亮清爽": "Bright & clean",
        "纯黑护眼": "True black, easy on eyes",
        "暖调柔和": "Warm & soft",
        "第二语言（学习语言）": "Second language (learning language)",
        "当框选的文字已经是你的第一语言时，自动翻译为第二语言（学习语言）。": "When the selected text is already in your first language, translate it into your second language (learning language).",
        # context menu / refresh
        "刷新界面": "Refresh interface",
        "重新加载数据": "Reload data",
        "切换页面": "Go to page",
        "最小化到托盘": "Minimize to tray",
        "已重新加载数据": "Data reloaded",
        "正在重启以加载最新版本…": "Restarting to load the latest version…",
        "无法自动重启，请手动重新打开 Nov": "Could not restart automatically. Please reopen Nov manually.",
        # popup translation view
        "自动识别": "Auto-detect",
        "正在翻译，请稍候…": "Translating…",
        " · 自动识别为 {lang}": " · Detected: {lang}",
        "自动识别为 {lang}": "Detected: {lang}",
        "由 {provider} 提供": "{provider}",
        "由 {provider} 提供 · 模型 {model}": "Provided by {provider} · model {model}",
        "由 {provider} 提供{source}": "{provider}{source}",
        "由 {provider} 提供 · 模型 {model}{source}": "Provided by {provider} · model {model}{source}",
        "翻译服务暂时不可用": "Translation service unavailable",
        "翻译失败，请检查网络连接后重试": "Translation failed. Check your network connection and try again.",
        "自动识别 → {lang}": "Auto-detect → {lang}",
        "已复制译文": "Translation copied",
        # popup dictionary view
        "正在词典中查询「{word}」…": "Looking up \"{word}\"…",
        "查词失败，请检查网络连接后重试": "Lookup failed. Check your network connection and try again.",
        "这句话更适合直接翻译": "This sentence is better translated directly",
        "词典里暂时没有收录": "Not found in the dictionary",
        "选中的内容更像是一句话或较长的表达，用「翻译」可以查看完整含义；词典更适合查询单词与固定短语。": "Your selection looks like a sentence or longer phrase. Use Translate for the full meaning; the dictionary is best for words and fixed phrases.",
        "没有找到这个表达的标准词条。可以换一个单词或短语试试，或者直接用翻译查看它的含义。": "No standard entry was found for this expression. Try another word or phrase, or use Translate to see its meaning.",
        "词典未收录标准释义，以下为网络释义与例句，仅供参考。": "No standard definition found; web definitions and examples below are for reference.",
        # popup toolbar / actions
        "Nov 划词弹窗": "Nov Selection Popup",
        "停止朗读": "Stop reading",
        "朗读选中文字": "Read selected text aloud",
        "翻译为 {lang}": "Translate into {lang}",
        "查阅词典：音标、释义与例句": "Dictionary: phonetics, definitions & examples",
        "复制选中文字": "Copy selected text",
        "在浏览器中搜索选中文字": "Search selected text in browser",
        "朗读失败，请检查音频设备或网络": "Read-aloud failed. Check your audio device or network.",
        "已复制选中文字": "Selected text copied",
        "已在浏览器中搜索": "Searching in browser",
        # providers / services
        "必应翻译": "Bing Translate",
        "Google 翻译": "Google Translate",
        "没有可翻译的文字": "No text to translate",
        "没有可查询的文字": "No text to look up",
        "翻译服务暂时不可用，请检查网络连接后重试": "Translation service is temporarily unavailable. Check your network connection and try again.",
        "词典服务连接失败：{error}": "Could not connect to the dictionary service: {error}",
        "词典服务返回了无法解析的数据": "The dictionary service returned data that could not be parsed",
        "词典服务返回了未知格式": "The dictionary service returned an unknown format",
        "未返回译文": "No translation returned",
        # concise settings
        "自定义 Nov 的偏好设置。": "Customize Nov's preferences.",
        "主题": "Theme",
        "同时应用于主窗口与划词弹窗。": "Applies to the main window and selection popup.",
        "修改后立即生效。": "Changes apply immediately.",
        "选中内容已是第一语言时，自动译为第二语言。": "Translate into it when the selection is already in your first language.",
        "通用": "General",
        "划词弹窗": "Selection popup",
        "拖选文字后自动弹出工具条。": "Shows a toolbar beside text you select in any app.",
        "关闭窗口后继续在后台运行；关闭则直接退出。": "Keeps Nov running in the background; turn off to quit on close.",
        "开机自启": "Launch at startup",
        "登录 Windows 后自动启动。": "Starts automatically after signing in to Windows.",
        "语音": "Voice",
        "自然语音": "Natural voice",
        "使用 Microsoft Edge 在线语音；关闭后使用 Windows 离线语音。": "Uses Microsoft Edge online voices; turn off for Windows offline speech.",
        "音色": "Voice",
        "朗读时使用的音色偏好；朗读不同语言时会自动匹配相近风格的音色（需开启自然语音）。": "Preferred voice for read-aloud. Other languages automatically use a matching style (requires natural voice).",
        "跟随语言（默认）": "Follow language (default)",
        "女声": "Female",
        "活泼开朗": "Lively & cheerful",
        "温柔亲切": "Gentle & warm",
        "冷静沉稳": "Calm & steady",
        "成熟稳重": "Mature & composed",
        "男声": "Male",
        "语速": "Speed",
        "朗读选中文字与译文时的语速（0.75× – 1.50×）。": "Reading speed for selected text and translations (0.75×–1.50×).",
        "AI 翻译": "AI translation",
        "启用 AI 翻译": "Enable AI translation",
        "支持 OpenAI 兼容接口，配置后优先使用 AI 翻译。": "Supports OpenAI-compatible APIs; uses AI translation first when configured.",
        "界面已刷新": "Interface refreshed",
        "刷新失败，请查看日志": "Refresh failed. Check the log.",
        "API 配置已保存": "API settings saved",
        "保存": "Save",
        "取消": "Cancel",
        "停止朗读": "Stop reading",
        "正在使用的模型": "Model in use",
        "免费模型（免 Key）": "Free model (no API key)",
        "切换当前翻译模型；展开配置或自定义配置模型后，点击保存才会记录。": "Switch the active translation model. In the expanded or custom-model forms, changes are recorded only after you click Save.",
        "展开 API 配置": "Show API settings",
        "自定义配置模型": "Custom model setup",
        "添加模型": "Add model",
        "请填写接口地址和模型名称": "Enter the API URL and model name",
        "已添加模型：{model}": "Model added: {model}",
        "删除模型": "Delete model",
        "已删除模型：{model}": "Model deleted: {model}",
        "确认删除": "Confirm delete",
        "确认移出": "Remove",
        "确认清空": "Clear",
        "确定要删除模型「{model}」吗？此操作无法撤销。": "Delete model \"{model}\"? This action cannot be undone.",
        "确认清空记录": "Clear history",
        "确定要清空最近划词记录吗？此操作无法撤销（统计数据不受影响）。": "Clear recent selection history? This action cannot be undone (statistics will not be affected).",
        "修改后需点击「保存」才会生效；未保存直接退出不会记录。": "Click Save to apply your changes. If you exit without saving, edits are discarded.",
        "收起 API 配置": "Hide API settings",
        "尚未保存模型": "No saved models yet",
        "未选择模型": "No model selected",
        "Token：输入 {prompt} · 输出 {completion} · 合计 {total}": "Tokens: input {prompt} · output {completion} · total {total}",
        "缓存结果，未消耗 Token": "Cached result, no tokens used",
        "接口未返回 Token 用量": "The API did not return token usage",
        "目标语言": "Target language",
        "框选内容默认翻译成该语言。": "The language selected text is translated into by default.",
        "当前规则：框选 {other} → 译为 {first}；框选 {first} → 译为 {second}": "Current rule: {other} → {first}; {first} → {second}",
        "选择目标语言": "Target language",
        "点击切换目标语言": "Click to change the target language",
        "拖动可移动弹窗": "Drag to move the popup",
        "关键知识点": "Key language points",
        "来自译文": "From the translation",
        "固定短语": "Fixed phrase",
        "固定搭配": "Collocation",
        "固定句型": "Sentence pattern",
        "语法结构": "Grammar",
        "准备中": "Preparing",
        "正在准备语音…": "Preparing audio…",
    },
}


def canonical_ui_language(code: object) -> str:
    """规范化界面语言代码，不支持的语言回退到简体中文。"""
    text = str(code or "").strip()
    return text if text in _UI_CODES else DEFAULT_UI_LANGUAGE


def ui_language_options() -> list[tuple[str, str]]:
    return list(UI_LANGUAGES)


def ui_language_label(code: object) -> str:
    canonical = canonical_ui_language(code)
    for item_code, label in UI_LANGUAGES:
        if item_code == canonical:
            return label
    return "简体中文"


def current_language() -> str:
    return _current


def localized_language_label(code: object) -> str:
    """语言名称显示：仅中文与英文，直接使用语言自身名称。"""
    from .languages import language_label

    return language_label(code)  # type: ignore[arg-type]


def set_language(code: object) -> str:
    """切换当前界面语言；返回规范化后的代码。"""
    global _current
    _current = canonical_ui_language(code)
    return _current


def t(text: str) -> str:
    """按当前界面语言翻译；无译文时回退到中文原文。"""
    if _current == DEFAULT_UI_LANGUAGE:
        return text
    return _TRANSLATIONS.get(_current, {}).get(text, text)


# 便捷别名
tr = t
