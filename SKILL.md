---
name: video-link-reader
description: >-
  本地纯净短视频链接解析与直看技能（0 广告、0 Playwright、纯 Python 标准库）。支持直接从用户粘贴的抖音（v.douyin.com / douyin.com）、小红书（xhslink.com / xiaohongshu.com，含视频与图文笔记）、微信视频号（weixin.qq.com/sph/...）分享文案或链接中提取无水印原画视频/图片并下载到临时目录，供 AI 直接观看画面与收听原声做分析拆解；默认阅后即焚不占硬盘，也可按用户要求保存到指定目录。凡用户直接发短视频平台分享链接/口令并要求“帮我看这个视频”“拆解这个对标”“解析/下载这个链接”时，必须先读取并执行本 Skill。
---

# 短视频链接直看与无水印解析（video-link-reader）

> 粘贴分享口令或链接 → 本地纯 Python 无水印拉取 → AI 直接观看画面与听原声拆解 → 默认阅后即焚（或按需保存）。

## 目录定位

被触发时，先确认本 Skill 根目录（`SKILL_DIR`，即包含本 `SKILL.md` 的目录，例如 `~/.gemini/config/skills/video-link-reader` 或 `~/.claude/skills/video-link-reader`），核心脚本位于 `SKILL_DIR/scripts/fetch_video.py`。

## 标准执行流程（4 步）

### 第 1 步：解析并下载到临时目录（或用户指定目录）

直接把用户发来的整段分享文案或链接传给脚本（脚本会自动正则提取 URL）：

```bash
# 默认模式：下载到系统临时目录（阅后即焚，不占硬盘）
python "<SKILL_DIR>/scripts/fetch_video.py" "<用户粘贴的链接或整段分享口令>" --json

# 保存模式：当用户明确要求保存到本地时，指定 --output-dir
python "<SKILL_DIR>/scripts/fetch_video.py" "<链接或口令>" --output-dir "<目标目录>" --json
```

> **Windows PowerShell 注意**：含特殊字符或中文的分享文案，务必用单引号 `'...'` 包裹参数传入。

### 第 2 步：观看画面与收听原声

拿到脚本返回的 JSON 后：
- **视频类（`media_type == "video"`）**：使用多模态文件读取工具读取 `files[0]`，同时加载画面帧与音频轨（建议 `FPS=1`、低/中画质以平衡速度与细节）。
- **图文笔记类（`media_type == "images"`）**：结合 JSON 里的 `title`、`description` 与 `files` 中的图片进行查看。

### 第 3 步：输出分析/拆解结果

结合视频的真实画面、节奏、钩子、原声台词与标题文案，回复用户。

### 第 4 步：阅后即焚清理

- 如果用户**没有**要求把视频留在电脑上（默认临时目录下载），看完并准备回复用户前，删除本次下载的临时目录（JSON 中的 `temp_dir`），保持零残留。
- 如果用户要求**保留/下载到电脑**，则不删除，并在回复中给出保存路径。

## 微信视频号说明

1. **推荐零落盘路线（无需在硬盘保存 Cookie）**：
   - 在已登录 `https://yuanbao.tencent.com` 的浏览器页面执行 `fetch("https://yuanbao.tencent.com/api/weixin/get_parse_result", { method: "POST", credentials: "include", headers: { "content-type": "application/json", "x-requested-with": "XMLHttpRequest", "x-source": "web" }, body: JSON.stringify({ type: "video_channel_url", url: "<视频号链接>", scene: 1 }) })`，提取返回的 `data.playable_url`。
   - 将 `playable_url` 传给脚本下载无水印 MP4：
     ```bash
     python "<SKILL_DIR>/scripts/fetch_video.py" "<视频号链接>" --wechat-playable-url "<playable_url>" --json
     ```
2. **备选本地 `.env` 路线**：复制 `.env.example` 为 `.env`，填入 `SPH_COOKIE=...`。

## 失败兜底原则

- **小红书防风控原则**：绝大部分手机 App 复制的 `xhslink.com` 分享短链均可免登录直接解析；严禁强行绑定主号 Cookie 抓取。
- **其他平台兜底**：若本机已安装 `yt-dlp`，脚本会自动尝试 `yt-dlp` 兜底。
