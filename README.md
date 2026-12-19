<p align="center">
  <img src="assets/nov.png" alt="Nov logo" width="112" />
</p>

<h1 align="center">Nov</h1>

<p align="center">一款面向 Windows 的桌面工具。</p>

<p align="center">
  <a href="https://github.com/Copper-X/Nov/releases/latest">下载最新版本</a> ·
  <a href="https://github.com/Copper-X/Nov/releases">发布记录</a> ·
  <a href="#开发与运行">开发与运行</a> ·
  <a href="LICENSE">MIT License</a>
</p>

---

## 简介

**Nov** 是一款原生 Windows 桌面应用。划选任意窗口中的文字即可呼出弹窗，进行快速翻译、查词与朗读；内置 AI 翻译与对话功能，支持多种界面语言、三套界面主题、本地语音输入与语音播报，并支持基于 GitHub Releases 的自动更新。

所有个人数据只保存在本机，不会上传到任何服务器，也不会包含在安装包中。

## 主要功能

### 划选翻译与查词
- 选中文字后自动呼出翻译弹窗，支持翻译、词典释义、朗读、复制与保存到生词本
- 支持中文、英文等主流语言自动识别与互译
- 划选弹窗与主界面都支持 **Light（浅色）**、**Night（深色）**、**Warm（暖色）** 三套主题

### 生词本与历史记录
- 收录查过的单词，支持词条管理、搜索与导出可读的 HTML 页面
- 自动保存划选、翻译、查询与朗读历史，支持搜索与按动作筛选

### AI 翻译与对话
- **AI 增强翻译**：支持 OpenAI 兼容接口（OpenAI、DeepSeek、智谱 GLM、本地 Ollama 等），显示每次 Token 用量
- **AI 英语对话**：
  - 先纠正表达错误，再给出自然回答，并附上纠错说明
  - 支持文字输入与本地语音输入（faster-whisper，首次使用时自动下载模型）
  - AI 回答可自动语音播报，也可随时暂停、继续或重播
  - 支持多会话对话记录，可随时编辑或撤回自己发过的消息
  - 支持通过 `AGENT.md` 自定义对话规则
  - 模型选择、模型列表刷新与模型删除集中在对话页面中管理

### 多语言界面
- 界面语言：简体中文、繁體中文、English、日本語、한국어、Deutsch、Русский、Français
- 第一语言（母语）与第二语言（学习语言）可在设置页自由选择

### 自动更新
- 启动后自动在后台检查 GitHub Releases 新版本（`Copper-X/Nov`）
- 发现新版本后在后台下载，完成后弹窗提示「立即更新 / 稍后」
- 点击「立即更新」自动覆盖安装并重启 Nov，无需重新下载安装包，个人数据全部保留
- 也可以在「设置 → 软件更新」中手动点击「检查更新」

## 下载与安装

1. 打开 [Releases](https://github.com/Copper-X/Nov/releases/latest) 页面。
2. 下载最新版本的 `Nov-<版本号>-win64.zip`。
3. 完整解压压缩包，保持 `InstallNov.exe` 与 `app` 文件夹在同一个目录中。
4. 双击 `InstallNov.exe`，在弹出的安装窗口中选择安装位置（默认 `%LOCALAPPDATA%\Programs\Nov`），可选择创建桌面快捷方式与开始菜单快捷方式。
5. 安装完成后可以在开始菜单、Windows 搜索以及「设置 → 应用」中找到 Nov。
6. 卸载：在开始菜单运行「卸载 Nov」，或在 Windows「设置 → 应用」中卸载；卸载时可选择是否保留个人数据。

> 系统要求：Windows 10 / 11（64 位）。划选翻译、AI 翻译、AI 对话、自动更新与在线语音播报需要联网；语音输入首次使用时需要联网下载本地语音识别模型（约 460 MB）。

## 模型配置

首次使用请在设置页配置接口地址、API Key 与模型名称。兼容任何 OpenAI 格式接口，例如：

- DeepSeek：`https://api.deepseek.com/v1`
- 智谱 GLM：`https://open.bigmodel.cn/api/paas/v4`
- 本地 Ollama：`http://localhost:11434/v1`

## 隐私与数据

Nov 的个人数据全部保存在本机的 `%APPDATA%\Nov` 目录中：

| 文件 / 目录 | 内容 |
| --- | --- |
| `settings.json` | 界面设置、语言、主题、模型与 API Key 配置 |
| `vocab.json` | 生词本 |
| `history.json` | 划选与翻译历史 |
| `chat_history.json` | 对话记录 |
| `AGENT.md` | 对话个性化规则 |
| `models/`、`tts_cache/` | 语音识别模型与语音缓存 |

安装目录仅包含程序文件；发布包不会包含个人配置、生词本、历史记录或对话内容。卸载时可选择是否删除 `%APPDATA%\Nov`。

## 开发与运行

环境要求：Python 3.13、Windows 10 / 11（64 位）。

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python main.py
```

也可以直接双击项目目录中的 `StartNov.bat` 启动；首次运行前可双击 `InstallDeps.bat` 创建虚拟环境并安装依赖。

依赖见 [requirements.txt](requirements.txt)，主要包括 PySide6、faster-whisper、edge-tts、zhconv 等。

### 项目结构

```text
Nov/
├─ main.py              程序入口
├─ nov/                 核心代码
│  ├─ app.py            应用控制器（主窗口、托盘、弹窗、自动更新调度）
│  ├─ config.py         设置、模型配置与默认 AGENT.md
│  ├─ capture.py        文字捕获
│  ├─ hooks.py          全局键鼠钩子
│  ├─ i18n.py           界面多语言
│  ├─ icons.py          图标与模型品牌图标
│  ├─ languages.py      语言识别与语言列表
│  ├─ storage.py        生词本、历史、对话记录存储
│  ├─ services/         翻译、对话、语音输入、语音播报、更新等服务
│  └─ ui/               主窗口、首页、生词本、对话、设置页、弹窗等界面
├─ assets/              应用图标与模型图标资源
├─ requirements.txt     Python 依赖
└─ LICENSE              MIT License
```

## 许可证

本项目基于 [MIT License](LICENSE) 开源。
