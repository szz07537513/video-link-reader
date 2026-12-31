#!/usr/bin/env python3
"""
纯净本地短视频链接解析与下载脚本（纯 Python 标准库，0 Playwright，0 第三方恶意依赖）
支持平台：
  - 小红书（xhslink.com / xiaohongshu.com）：免登录解析无水印视频与图文
  - 抖音（v.douyin.com / douyin.com / iesdouyin.com）：免登录解析无水印视频
  - 微信视频号（weixin.qq.com/sph/...）：支持本机腾讯元宝官方接口（需配置 .env），可选公共中转
  - 其他平台：若本机已安装 yt-dlp 则自动兜底
"""

import argparse
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parents[1]
ENV_FILE = SKILL_DIR / ".env"

MOBILE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) "
    "AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1"
)
DESKTOP_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)


def load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        k, v = k.strip(), v.strip().strip('"').strip("'")
        if k and v:
            os.environ.setdefault(k, v)


def extract_url(text: str) -> str:
    m = re.search(r"https?://[^\s<>\"'，。！？；：、\]\)）】]+", text)
    if not m:
        raise RuntimeError("未在输入内容中找到有效的 http/https 链接")
    return m.group(0).rstrip(".,;:!?，。！？；：")


def detect_platform(url: str) -> str:
    low = url.lower()
    if "xiaohongshu.com" in low or "xhslink.com" in low:
        return "xiaohongshu"
    if "douyin.com" in low or "iesdouyin.com" in low:
        return "douyin"
    if "weixin.qq.com/sph" in low or "channels.weixin.qq.com" in low:
        return "wechat_channels"
    if "kuaishou.com" in low or "chenzhongtech.com" in low:
        return "kuaishou"
    if "bilibili.com" in low or "b23.tv" in low:
        return "bilibili"
    return "other"


def safe_filename(name: str, max_len: int = 60) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]+', "_", (name or "").strip())
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" .")
    return cleaned[:max_len] or "video"


def http_get_text(url: str, headers: dict, timeout: int = 20):
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        final_url = resp.geturl()
        html = resp.read().decode("utf-8", errors="ignore")
    return final_url, html


def http_post_json(url: str, payload: dict, headers: dict, timeout: int = 30) -> dict:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        body = resp.read().decode("utf-8", errors="ignore")
    return json.loads(body)


def download_binary(url: str, out_path: Path, headers: dict | None = None, timeout: int = 120) -> int:
    req_headers = {"User-Agent": MOBILE_UA}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(out_path, "wb") as f:
        total = 0
        while True:
            chunk = resp.read(512 * 1024)
            if not chunk:
                break
            f.write(chunk)
            total += len(chunk)
    if total < 1024:
        out_path.unlink(missing_ok=True)
        raise RuntimeError("下载的文件异常过小，可能链接已失效或被平台拦截")
    return total


# ==================== 小红书解析 ====================
def parse_xiaohongshu(url: str, out_dir: Path) -> dict:
    headers = {
        "User-Agent": MOBILE_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    final_url, html = http_get_text(url, headers)
    m = re.search(r"window\.__INITIAL_STATE__\s*=\s*(\{.*?\})</script>", html, re.S)
    if not m:
        raise RuntimeError("小红书页面未返回笔记数据，可能触发登录验证，请重新从 App 复制最新分享短链")

    raw_json = m.group(1).replace("\\u002F", "/")
    # 将 JS undefined 替换为 JSON null
    clean_json = re.sub(r":\s*undefined\b", ": null", raw_json)
    clean_json = re.sub(r",\s*undefined\b", ", null", clean_json)

    title = ""
    desc = ""
    author = ""
    video_urls = []
    image_urls = []

    try:
        state = json.loads(clean_json)
        # 兼容手机端和桌面端不同层级结构
        note = None
        note_data = state.get("noteData") or {}
        if isinstance(note_data, dict):
            data_node = note_data.get("data") or {}
            if isinstance(data_node, dict) and data_node.get("noteData"):
                note = data_node.get("noteData")
        if not note:
            note_map = (state.get("note") or {}).get("noteDetailMap") or {}
            if isinstance(note_map, dict):
                for v in note_map.values():
                    if isinstance(v, dict) and v.get("note"):
                        note = v["note"]
                        break

        if isinstance(note, dict):
            title = note.get("title") or ""
            desc = note.get("desc") or ""
            user = note.get("user") or {}
            author = user.get("nickName") or user.get("nickname") or ""

            # 提取视频流（优先 h264）
            video = note.get("video") or {}
            stream = (video.get("media") or {}).get("stream") or {}
            for codec in ("h264", "av1", "h265"):
                items = stream.get(codec) or []
                for it in items:
                    if isinstance(it, dict):
                        if it.get("masterUrl"):
                            video_urls.append(it["masterUrl"])
                        for b in it.get("backupUrls") or []:
                            video_urls.append(b)
            # 兜底 originVideoKey
            origin_key = ((video.get("consumer") or {}).get("originVideoKey")) or ""
            if origin_key:
                video_urls.insert(0, f"https://sns-video-bd.xhscdn.com/{origin_key.lstrip('/')}")

            # 提取图集
            for img in note.get("imageList") or []:
                if isinstance(img, dict):
                    u = img.get("urlDefault") or img.get("url") or ""
                    if u:
                        image_urls.append(u)
    except Exception:
        pass

    # 若 JSON 路径变动，正则兜底提取 mp4
    if not video_urls:
        video_urls = re.findall(r"https?://[^\"'\s\\]+\.mp4[^\"'\s\\]*", raw_json)

    # 去重
    seen = set()
    uniq_videos = []
    for u in video_urls:
        u = u.replace("\\/", "/")
        if u not in seen:
            seen.add(u)
            uniq_videos.append(u)

    if uniq_videos:
        out_path = out_dir / f"xhs_{safe_filename(title or 'video')}_{int(time.time())}.mp4"
        last_err = None
        for v_url in uniq_videos[:5]:
            try:
                size = download_binary(v_url, out_path, headers={"Referer": "https://www.xiaohongshu.com/"})
                return {
                    "ok": True,
                    "platform": "xiaohongshu",
                    "media_type": "video",
                    "title": title,
                    "author": author,
                    "description": desc,
                    "source_url": final_url,
                    "files": [str(out_path)],
                    "size_bytes": size,
                }
            except Exception as exc:
                last_err = exc
        raise RuntimeError(f"小红书视频下载失败: {last_err}")

    if image_urls:
        saved = []
        for idx, i_url in enumerate(image_urls[:12], 1):
            img_path = out_dir / f"xhs_{safe_filename(title or 'note')}_{idx:02d}.jpg"
            try:
                download_binary(i_url, img_path, headers={"Referer": "https://www.xiaohongshu.com/"})
                saved.append(str(img_path))
            except Exception:
                continue
        if saved:
            return {
                "ok": True,
                "platform": "xiaohongshu",
                "media_type": "images",
                "title": title,
                "author": author,
                "description": desc,
                "source_url": final_url,
                "files": saved,
            }

    raise RuntimeError("未能从小红书页面提取到视频或图片，该笔记可能受登录墙限制")


# ==================== 抖音解析 ====================
def parse_douyin(url: str, out_dir: Path) -> dict:
    headers = {
        "User-Agent": MOBILE_UA,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    final_url, html = http_get_text(url, headers)

    # 提取 19 位数字视频 ID
    vid_match = re.search(r"/(?:video|note|slides)/(\d{15,22})", final_url) or re.search(r"modal_id=(\d{15,22})", final_url)
    if vid_match:
        video_id = vid_match.group(1)
        share_url = f"https://www.iesdouyin.com/share/video/{video_id}/"
        try:
            _, share_html = http_get_text(share_url, headers)
            if "_ROUTER_DATA" in share_html:
                html = share_html
                final_url = share_url
        except Exception:
            pass

    title = ""
    author = ""
    video_urls = []
    image_urls = []

    m = re.search(r"window\._ROUTER_DATA\s*=\s*(\{.*?\})</script>", html, re.S)
    if m:
        try:
            data = json.loads(m.group(1))
            loader = data.get("loaderData") or {}
            item = None
            for k, v in loader.items():
                if isinstance(v, dict):
                    res = v.get("videoInfoRes") or {}
                    items = res.get("item_list") or []
                    if items:
                        item = items[0]
                        break
            if isinstance(item, dict):
                title = item.get("desc") or ""
                author = (item.get("author") or {}).get("nickname") or ""
                play_addr = (item.get("video") or {}).get("play_addr") or {}
                for u in play_addr.get("url_list") or []:
                    # playwm -> play 获取无水印原画
                    video_urls.append(u.replace("playwm", "play"))
                for img in item.get("images") or []:
                    u_list = img.get("url_list") or []
                    if u_list:
                        image_urls.append(u_list[-1])
        except Exception:
            pass

    if video_urls:
        out_path = out_dir / f"dy_{safe_filename(title or 'video')}_{int(time.time())}.mp4"
        last_err = None
        for v_url in video_urls[:4]:
            try:
                size = download_binary(v_url, out_path, headers={"Referer": "https://www.douyin.com/"})
                return {
                    "ok": True,
                    "platform": "douyin",
                    "media_type": "video",
                    "title": title,
                    "author": author,
                    "description": title,
                    "source_url": final_url,
                    "files": [str(out_path)],
                    "size_bytes": size,
                }
            except Exception as exc:
                last_err = exc
        raise RuntimeError(f"抖音无水印视频下载失败: {last_err}")

    if image_urls:
        saved = []
        for idx, i_url in enumerate(image_urls[:12], 1):
            img_path = out_dir / f"dy_{safe_filename(title or 'note')}_{idx:02d}.jpg"
            try:
                download_binary(i_url, img_path, headers={"Referer": "https://www.douyin.com/"})
                saved.append(str(img_path))
            except Exception:
                continue
        if saved:
            return {
                "ok": True,
                "platform": "douyin",
                "media_type": "images",
                "title": title,
                "author": author,
                "description": title,
                "source_url": final_url,
                "files": saved,
            }

    raise RuntimeError("未能从抖音分享页直接提取视频，可尝试用 yt-dlp 兜底或更换最新分享短链")


# ==================== 微信视频号解析 ====================
def _normalize_sph_url(url: str) -> str:
    parsed = urllib.parse.urlparse(url)
    if "weixin.qq.com" in parsed.netloc and "/sph/" in parsed.path:
        return url
    if "channels.weixin.qq.com" in parsed.netloc:
        qs = urllib.parse.parse_qs(parsed.query)
        sid = (qs.get("id") or [""])[0]
        if sid:
            return f"https://weixin.qq.com/sph/{sid}"
    return url


def _wechat_feed_info(export_id: str, general_token: str) -> dict:
    rid = f"{int(time.time()):x}-" + "".join(random.choice("0123456789abcdef") for _ in range(8))
    api_url = (
        "https://channels.weixin.qq.com/finder-preview/api/feed/get_feed_info"
        f"?_rid={rid}&_pageUrl=https:%2F%2Fchannels.weixin.qq.com%2Ffinder-preview%2Fpages%2Ffeed"
    )
    referer = (
        "https://channels.weixin.qq.com/finder-preview/pages/feed"
        f"?entry_card_type=48&comment_scene=39&appid=0"
        f"&token={urllib.parse.quote(general_token)}&entry_scene=0&eid={urllib.parse.quote(export_id)}"
    )
    headers = {
        "Accept": "application/json, text/plain, */*",
        "Content-Type": "application/json",
        "Origin": "https://channels.weixin.qq.com",
        "Referer": referer,
        "User-Agent": DESKTOP_UA,
    }
    return http_post_json(
        api_url,
        {"baseReq": {"generalToken": general_token}, "exportId": export_id},
        headers,
    )


def parse_wechat_channels(
    url: str,
    out_dir: Path,
    allow_public_worker: bool = False,
    playable_url: str = "",
    export_id_override: str = "",
) -> dict:
    share_url = _normalize_sph_url(url)
    cookie = os.getenv("SPH_COOKIE") or os.getenv("YUANBAO_COOKIE") or ""
    feed = None
    parsed_meta = {}

    if playable_url:
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(playable_url).query)
        token = (qs.get("token") or [""])[0]
        eid = (qs.get("eid") or qs.get("exportId") or [""])[0] or export_id_override
        if not token or not eid:
            raise RuntimeError("传入的 playable_url 缺少有效 token 或 eid")
        feed = _wechat_feed_info(eid, token)
    elif cookie:
        yb_headers = {
            "accept": "application/json, text/plain, */*",
            "content-type": "application/json",
            "origin": "https://yuanbao.tencent.com",
            "referer": "https://yuanbao.tencent.com/",
            "user-agent": DESKTOP_UA,
            "x-requested-with": "XMLHttpRequest",
            "x-source": "web",
            "cookie": cookie,
        }
        res = http_post_json(
            "https://yuanbao.tencent.com/api/weixin/get_parse_result",
            {"type": "video_channel_url", "url": share_url, "scene": 1},
            yb_headers,
        )
        if res.get("code") not in (None, 0):
            raise RuntimeError(f"腾讯元宝解析失败（可能 Cookie 已过期）: {res.get('msg') or res.get('code')}")
        parsed_meta = res.get("data") or {}
        playable = parsed_meta.get("playable_url") or ""
        qs = urllib.parse.parse_qs(urllib.parse.urlparse(playable).query)
        token = (qs.get("token") or [""])[0]
        eid = (qs.get("eid") or qs.get("exportId") or [""])[0] or (parsed_meta.get("wx_export_id") or "")
        if not token or not eid:
            raise RuntimeError("元宝接口未返回有效 token/eid，请更新 .env 中的 SPH_COOKIE")
        feed = _wechat_feed_info(eid, token)
    elif allow_public_worker:
        feed = http_post_json(
            "https://sph.litao.workers.dev/api/fetch_video_profile",
            {"url": share_url},
            {"Content-Type": "application/json", "User-Agent": DESKTOP_UA},
        )
    else:
        raise RuntimeError(
            "微信视频号解析需要配置本机腾讯元宝 Cookie（在技能目录 .env 中填写 SPH_COOKIE），"
            "或在获得用户同意后加 --allow-public-worker 使用公共中转解析"
        )

    data = (feed or {}).get("data") or {}
    feed_info = data.get("feedInfo") or {}
    author_info = data.get("authorInfo") or {}
    video_url = (
        ((feed_info.get("h264VideoInfo") or {}).get("videoUrl") or "").strip()
        or (feed_info.get("videoUrl") or "").strip()
        or ((feed_info.get("h265VideoInfo") or {}).get("videoUrl") or "").strip()
    )
    if not video_url:
        raise RuntimeError("未获取到视频号可下载视频流")

    desc = feed_info.get("description") or parsed_meta.get("desc") or "wechat_video"
    author = author_info.get("nickname") or parsed_meta.get("author") or ""
    title = f"{author}-{desc}" if author else desc
    out_path = out_dir / f"sph_{safe_filename(title)}_{int(time.time())}.mp4"
    size = download_binary(
        video_url,
        out_path,
        headers={"User-Agent": DESKTOP_UA, "Referer": "https://channels.weixin.qq.com/"},
    )
    return {
        "ok": True,
        "platform": "wechat_channels",
        "media_type": "video",
        "title": title,
        "author": author,
        "description": desc,
        "source_url": share_url,
        "files": [str(out_path)],
        "size_bytes": size,
    }


# ==================== yt-dlp 兜底 ====================
def parse_with_ytdlp(url: str, out_dir: Path) -> dict:
    if not shutil.which("yt-dlp"):
        raise RuntimeError("本机未安装 yt-dlp，无法兜底解析该平台链接")
    start = time.time()
    template = str(out_dir / "%(title).60B-%(id)s.%(ext)s")
    cmd = [
        "yt-dlp",
        "-f",
        "bestvideo[height<=1080]+bestaudio/best[height<=1080]/best",
        "--merge-output-format",
        "mp4",
        "--no-playlist",
        "-o",
        template,
        url,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(f"yt-dlp 下载失败: {proc.stderr[-300:]}")
    files = [
        p for p in out_dir.iterdir()
        if p.is_file() and p.stat().st_mtime >= start - 2 and p.suffix.lower() in (".mp4", ".mkv", ".webm")
    ]
    if not files:
        raise RuntimeError("yt-dlp 执行完成但未生成视频文件")
    target = max(files, key=lambda p: p.stat().st_mtime)
    return {
        "ok": True,
        "platform": detect_platform(url),
        "media_type": "video",
        "title": target.stem,
        "author": "",
        "description": "",
        "source_url": url,
        "files": [str(target)],
        "size_bytes": target.stat().st_size,
    }


def main():
    load_dotenv(ENV_FILE)
    parser = argparse.ArgumentParser(description="纯净本地短视频链接解析与下载工具")
    parser.add_argument("input_text", help="短视频链接或整段分享口令")
    parser.add_argument("--output-dir", default="", help="指定保存目录；不填则默认存到系统临时目录（阅后即焚）")
    parser.add_argument("--allow-public-worker", action="store_true", help="微信视频号未配本地 Cookie 时允许使用公共 Worker")
    parser.add_argument("--wechat-playable-url", default="", help="直接传入腾讯元宝返回的 playable_url（无需在硬盘保存明文 Cookie）")
    parser.add_argument("--wechat-export-id", default="", help="可选：配合 --wechat-playable-url 传入 wx_export_id")
    parser.add_argument("--json", action="store_true", help="以 JSON 格式输出结果")
    args = parser.parse_args()

    is_temp = not bool(args.output_dir)
    if is_temp:
        out_dir = Path(tempfile.mkdtemp(prefix="tata_vid_"))
    else:
        out_dir = Path(args.output_dir).expanduser().resolve()
        out_dir.mkdir(parents=True, exist_ok=True)

    try:
        url = extract_url(args.input_text)
        platform = detect_platform(url)
        if platform == "xiaohongshu":
            try:
                res = parse_xiaohongshu(url, out_dir)
            except Exception as exc:
                if shutil.which("yt-dlp"):
                    res = parse_with_ytdlp(url, out_dir)
                else:
                    raise exc
        elif platform == "douyin":
            try:
                res = parse_douyin(url, out_dir)
            except Exception as exc:
                if shutil.which("yt-dlp"):
                    res = parse_with_ytdlp(url, out_dir)
                else:
                    raise exc
        elif platform == "wechat_channels":
            res = parse_wechat_channels(
                url,
                out_dir,
                allow_public_worker=args.allow_public_worker,
                playable_url=args.wechat_playable_url,
                export_id_override=args.wechat_export_id,
            )
        else:
            res = parse_with_ytdlp(url, out_dir)

        res["is_temp"] = is_temp
        res["temp_dir"] = str(out_dir) if is_temp else ""
    except Exception as exc:
        if is_temp and out_dir.exists():
            shutil.rmtree(out_dir, ignore_errors=True)
        err = {"ok": False, "error": str(exc)}
        if args.json:
            print(json.dumps(err, ensure_ascii=False))
        else:
            print(f"[ERROR] {exc}", file=sys.stderr)
        sys.exit(1)

    if args.json:
        print(json.dumps(res, ensure_ascii=False))
    else:
        print(f"[OK] 平台: {res['platform']} | 类型: {res['media_type']}")
        print(f"标题: {res.get('title') or '(无)'}")
        print(f"作者: {res.get('author') or '(无)'}")
        for f in res["files"]:
            print(f"文件: {f}")


if __name__ == "__main__":
    main()
