"""
🎵 桌面听歌识曲 + 歌词显示
静默监听环境音乐 → AudD API 识别 → lrclib.net 拉歌词 → 悬浮窗显示

依赖: pip install pyaudio requests pystray Pillow
运行: pythonw main.pyw (无控制台窗口)
"""

import io
import json
import threading
import time
import wave
import os
import sys
import tkinter as tk
from tkinter import font as tkfont

import pyaudio
import requests

try:
    import pystray
    from PIL import Image, ImageDraw
    HAS_TRAY = True
except ImportError:
    HAS_TRAY = False

# ─── 配置 ─────────────────────────────────────────────────────
AUDD_API_TOKEN = os.environ.get("AUDD_API_TOKEN", "")
SAMPLE_INTERVAL = 45        # 每 45 秒采样一次
RECORD_SECONDS = 10         # 每次录 10 秒
SAMPLE_RATE = 44100
CHANNELS = 1
CHUNK = 1024
LYRICS_DISPLAY_TIME = 15    # 歌词悬浮窗显示 15 秒
AUDD_ENDPOINT = "https://api.audd.io/"
LRCLIB_ENDPOINT = "https://lrclib.net/api/get"

# ─── 录音 ─────────────────────────────────────────────────────

def record_audio(seconds=RECORD_SECONDS):
    """录制麦克风音频，返回 WAV bytes"""
    pa = pyaudio.PyAudio()
    stream = pa.open(
        format=pyaudio.paInt16,
        channels=CHANNELS,
        rate=SAMPLE_RATE,
        input=True,
        frames_per_buffer=CHUNK,
    )
    frames = []
    for _ in range(0, int(SAMPLE_RATE / CHUNK * seconds)):
        frames.append(stream.read(CHUNK, exception_on_overflow=False))
    stream.stop_stream()
    stream.close()
    pa.terminate()

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(CHANNELS)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(b"".join(frames))
    buf.seek(0)
    return buf


# ─── 识别 ─────────────────────────────────────────────────────

def identify_song(audio_buf):
    """调用 AudD API 识别歌曲，返回 dict 或 None"""
    if not AUDD_API_TOKEN:
        return None
    try:
        resp = requests.post(
            AUDD_ENDPOINT,
            data={"api_token": AUDD_API_TOKEN, "return": "apple_music,spotify"},
            files={"file": ("recording.wav", audio_buf, "audio/wav")},
            timeout=30,
        )
        data = resp.json()
        if data.get("status") == "success" and data.get("result"):
            return data["result"]
    except Exception as e:
        print(f"[identify] error: {e}")
    return None


# ─── 歌词 ─────────────────────────────────────────────────────

def fetch_lyrics(artist, title):
    """从 lrclib.net 获取歌词，返回纯文本或 None"""
    try:
        resp = requests.get(
            LRCLIB_ENDPOINT,
            params={"artist_name": artist, "track_name": title},
            timeout=10,
        )
        if resp.status_code == 200:
            data = resp.json()
            # 优先同步歌词，其次纯文本
            if data.get("syncedLyrics"):
                # 去掉时间戳 [mm:ss.xx]
                lines = []
                for line in data["syncedLyrics"].split("\n"):
                    text = line.split("]", 1)[-1].strip() if "]" in line else line.strip()
                    if text:
                        lines.append(text)
                return "\n".join(lines)
            if data.get("plainLyrics"):
                return data["plainLyrics"]
    except Exception as e:
        print(f"[lyrics] error: {e}")
    return None


# ─── 悬浮窗 ───────────────────────────────────────────────────

class LyricsOverlay:
    """半透明悬浮窗显示歌名 + 歌词"""

    def __init__(self):
        self.root = None
        self._visible = False

    def show(self, title, artist, lyrics):
        if self._visible:
            return
        self._visible = True
        threading.Thread(target=self._display, args=(title, artist, lyrics), daemon=True).start()

    def _display(self, title, artist, lyrics):
        root = tk.Tk()
        self.root = root
        root.title("")
        root.overrideredirect(True)
        root.attributes("-topmost", True)
        root.attributes("-alpha", 0.92)
        root.configure(bg="#1a1a2e")

        # 屏幕右下角
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        w, h = 380, 320
        x, y = sw - w - 30, sh - h - 80
        root.geometry(f"{w}x{h}+{x}+{y}")

        # 圆角模拟
        frame = tk.Frame(root, bg="#1a1a2e", padx=20, pady=15)
        frame.pack(fill="both", expand=True)

        # 歌名
        title_font = tkfont.Font(family="Microsoft YaHei UI", size=13, weight="bold")
        tk.Label(frame, text=f"🎵 {title}", font=title_font, fg="#e0e0e0", bg="#1a1a2e", anchor="w").pack(fill="x")

        # 歌手
        artist_font = tkfont.Font(family="Microsoft YaHei UI", size=10)
        tk.Label(frame, text=artist, font=artist_font, fg="#888", bg="#1a1a2e", anchor="w").pack(fill="x", pady=(2, 10))

        # 歌词（可滚动）
        lyrics_font = tkfont.Font(family="Microsoft YaHei UI", size=10)
        text_widget = tk.Text(
            frame, font=lyrics_font, fg="#ccc", bg="#1a1a2e",
            wrap="word", relief="flat", height=10, state="disabled",
            insertbackground="#ccc", selectbackground="#333",
        )
        text_widget.pack(fill="both", expand=True)
        text_widget.config(state="normal")
        display_text = lyrics if lyrics else "（未找到歌词）"
        text_widget.insert("1.0", display_text)
        text_widget.config(state="disabled")

        # 自动关闭
        root.after(LYRICS_DISPLAY_TIME * 1000, root.destroy)
        root.mainloop()
        self._visible = False
        self.root = None


# ─── 主循环 ───────────────────────────────────────────────────

class MusicRecognizer:
    def __init__(self):
        self.running = True
        self.overlay = LyricsOverlay()
        self.last_song = None  # 避免重复显示同一首歌

    def loop(self):
        print("[main] 听歌识曲已启动，静默监听中...")
        while self.running:
            try:
                audio = record_audio()
                result = identify_song(audio)
                if result:
                    title = result.get("title", "未知")
                    artist = result.get("artist", "未知")
                    song_key = f"{artist}-{title}"

                    if song_key != self.last_song:
                        self.last_song = song_key
                        print(f"[识别] {artist} - {title}")
                        lyrics = fetch_lyrics(artist, title)
                        self.overlay.show(title, artist, lyrics)
                    else:
                        print(f"[跳过] 同一首歌: {title}")
                else:
                    print("[监听] 未识别到歌曲")
            except Exception as e:
                print(f"[error] {e}")

            # 等待下一次采样
            for _ in range(SAMPLE_INTERVAL):
                if not self.running:
                    break
                time.sleep(1)

        print("[main] 已停止")

    def stop(self):
        self.running = False


# ─── 系统托盘 ─────────────────────────────────────────────────

def create_tray_icon(recognizer):
    if not HAS_TRAY:
        return None

    # 生成简单图标（音符）
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.ellipse([16, 36, 36, 52], fill="#6366f1")
    draw.rectangle([32, 12, 36, 44], fill="#6366f1")
    draw.ellipse([28, 8, 44, 20], fill="#6366f1")

    def on_pause(icon, item):
        recognizer.running = not recognizer.running
        state = "暂停" if not recognizer.running else "恢复"
        print(f"[tray] {state}")

    def on_exit(icon, item):
        recognizer.stop()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("暂停/恢复", on_pause),
        pystray.MenuItem("退出", on_exit),
    )

    icon = pystray.Icon("music-recognizer", img, "听歌识曲", menu)
    return icon


# ─── 入口 ─────────────────────────────────────────────────────

def main():
    if not AUDD_API_TOKEN:
        # 无 token 时弹提示
        root = tk.Tk()
        root.withdraw()
        from tkinter import messagebox
        messagebox.showwarning(
            "听歌识曲",
            "请设置环境变量 AUDD_API_TOKEN\n\n"
            "获取方式：https://audd.io/ 注册免费账号\n"
            "免费额度：300 次/月\n\n"
            "设置方法：\n"
            "系统环境变量 → 新建 AUDD_API_TOKEN = 你的token"
        )
        root.destroy()
        return

    recognizer = MusicRecognizer()

    # 启动识别循环
    worker = threading.Thread(target=recognizer.loop, daemon=True)
    worker.start()

    # 启动托盘
    icon = create_tray_icon(recognizer)
    if icon:
        icon.run()
    else:
        # 无托盘时阻塞等待
        try:
            while recognizer.running:
                time.sleep(1)
        except KeyboardInterrupt:
            recognizer.stop()


if __name__ == "__main__":
    main()
