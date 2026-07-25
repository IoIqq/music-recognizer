# 🎵 桌面听歌识曲 + 歌词显示

静默监听环境音乐 → AudD API 识别歌曲 → lrclib.net 拉歌词 → 桌面悬浮窗显示。

类似桌面版 Shazam + 桌面歌词。

## 功能

- 后台静默运行，每 45 秒自动采样麦克风
- 识别到歌曲后自动弹出半透明悬浮窗显示歌名 + 歌词
- 系统托盘图标，右键可暂停/退出
- 同一首歌不重复弹窗
- 纯 Python，无需 Electron，资源占用极低

## 安装

```bash
pip install -r requirements.txt
```

> Windows 下 pyaudio 如果安装失败，用：`pip install pipwin && pipwin install pyaudio`

## 配置

设置环境变量：

```
AUDD_API_TOKEN=你的token
```

获取方式：[audd.io](https://audd.io/) 注册免费账号，免费额度 300 次/月。

## 运行

```bash
pythonw main.pyw
```

双击 `main.pyw` 也可以（Windows 下无控制台窗口）。

## 工作原理

1. 每 45 秒录制 10 秒麦克风音频
2. 发送到 [AudD API](https://audd.io/) 识别歌曲
3. 识别成功后从 [lrclib.net](https://lrclib.net/) 获取歌词
4. 弹出半透明悬浮窗显示 15 秒后自动消失

## 技术栈

- `pyaudio` — 麦克风录音
- `requests` — API 调用
- `tkinter` — 悬浮窗（Python 自带）
- `pystray` + `Pillow` — 系统托盘图标
