# video-link-reader

[中文](#简介) | [English](#english-summary)

> **让 AI 助手直接“看懂”抖音、小红书、微信视频号分享链接的纯净本地 Skill。**
> **0 第三方依赖（纯 Python 标准库） · 0 Playwright · 0 广告 · 默认阅后即焚不占硬盘**

---

## 简介

平时给 AI 助手（如 Antigravity / Claude Code / Cursor）发送抖音、小红书、微信视频号的分享链接时，AI 往往因为登录墙和反爬加密无法直接查看视频画面和原声。

`video-link-reader` 是一款专为多模态 AI Agent 设计的本地轻量技能：
- **丢链接就能看**：直接粘贴 App 复制出来的整段分享口令或 URL，AI 自动提取无水印原画视频/图文并调用多模态能力观看画面、收听原声。
- **纯 Python 标准库**：不需要安装任何第三方 Python 包（无需 `pip install`），不依赖 Playwright 或无头浏览器，Windows / macOS 开箱即用。
- **多平台支持**：
  - **抖音**（`v.douyin.com` / `douyin.com`）：免登录、0 Cookie 直接提取无水印视频与图文。
  - **小红书**（`xhslink.com` / `xiaohongshu.com`）：免登录解析分享短链的无水印视频与图集，保护账号不触碰风控。
  - **微信视频号**（`weixin.qq.com/sph/...`）：支持直连腾讯元宝官方接口解析（零第三方中转、可选 0 明文 Cookie 落盘路线）。
  - **其他平台**：若本机已安装 `yt-dlp`，自动兜底支持 B站、YouTube 等平台。
- **默认阅后即焚**：默认下载到系统临时目录，AI 看完画面和原声后自动删除临时文件，不占硬盘；需要留存时可指定保存到桌面或任意目录。

---

## 快速安装

将本仓库下载或克隆到你的 AI 工具全局技能目录即可（无需安装依赖）：

- **Antigravity**：放到 `~/.gemini/config/skills/video-link-reader/`
- **Claude Code / Codex**：放到 `~/.claude/skills/video-link-reader/` 或 `~/.codex/skills/video-link-reader/`
- **Cursor**：将本目录放入项目的 `.cursor/skills/video-link-reader/`

### 环境要求
- Python 3.9+（仅使用标准库）
- *(可选)* 如需解析 B站 / YouTube 等其他平台，可额外安装 `yt-dlp`

---

## 使用方式

### 1. 在 AI 对话中直接用
安装好 Skill 后，直接在对话里粘贴平台分享口令或链接即可，例如：
- `帮我看看这个视频讲了什么：https://v.douyin.com/xxxxxx/`
- `拆解一下这个小红书爆款的节奏：https://xhslink.com/xxxxxx`
- `帮我看这个视频号，并把原视频存到桌面：https://weixin.qq.com/sph/xxxxxx`

### 2. 命令行单独测试
```bash
# 下载到临时目录并输出 JSON 元数据
python scripts/fetch_video.py "https://xhslink.com/o/xxxxxx" --json

# 保存到指定目录
python scripts/fetch_video.py "https://v.douyin.com/xxxxxx/" --output-dir "./downloads"
```

### 3. 微信视频号配置（可选）
抖音与小红书无需任何配置即可使用。如需解析微信视频号：
- **方式 A（推荐，无明文 Cookie 落盘）**：在已登录 `https://yuanbao.tencent.com` 的浏览器中调用解析接口获取 `playable_url`，通过 `--wechat-playable-url` 传给脚本。
- **方式 B（本地 `.env`）**：复制 `.env.example` 为 `.env`，填入在 `yuanbao.tencent.com` 登录后获取的 `SPH_COOKIE`。

---

## English Summary

**video-link-reader** is a zero-dependency (pure Python standard library) Agent Skill that enables multimodal AI assistants (Antigravity, Claude Code, Cursor, etc.) to directly fetch and watch watermark-free videos or image notes from **Douyin**, **Xiaohongshu (RED)**, and **WeChat Channels**.

- **Zero external dependencies & zero Playwright**: Pure Python 3 standard library.
- **Read-and-burn workflow**: Downloads to a temporary directory by default and cleans up after the AI watches the video, keeping disk usage at zero (or saves locally on request).
- **Privacy-first**: Direct requests only; no third-party relay servers required.

---

## 免责声明 / Disclaimer

本项目仅用于个人学习、技术研究与多模态 AI 辅助分析，请严格遵守各平台服务条款及原作者版权，切勿用于任何商业侵权、大规模爬取或违规用途。
