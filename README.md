# Apple Music 歌詞懸浮窗（apple-music-lyrics-overlay）

在 Windows 上播放 **Apple Music** 時，就算切換到其他視窗，也能在螢幕上看見同步歌詞的小工具。

## 功能（第一版）

- 無邊框、透明背景、永遠置頂的歌詞視窗。
- 目前這一句歌詞以大字、白色顯示，上一句和後面兩句以較暗的字顯示。
- 文字加上黑色描邊，在任何背景上都看得清楚。
- 從 Windows 的「正在播放」資訊（SMTC）讀取 Apple Music 目前播放的歌曲、播放狀態和進度，**只讀取，不會控制或改變播放**。
- 從免費的 [LRCLIB](https://lrclib.net) 下載歌詞：優先使用有時間軸的同步歌詞，沒有的話改用純文字歌詞。
- 下載過的歌詞會存在本機的 `cache/lyrics/` 資料夾，不會上傳到 Git。
- 用滑鼠左鍵拖動視窗，位置會被記住。
- 在歌詞視窗上按右鍵，或在系統匣（右下角）圖示上按右鍵，可以：
  - 鎖定位置
  - 開啟滑鼠穿透（點擊會穿過歌詞窗，操作下面的視窗）
  - 歌詞提前／延後 0.5 秒
  - 放大／縮小字體
  - 把視窗移回螢幕底部中央
  - 結束程式
- 沒有播放音樂、找不到歌詞、歌詞下載失敗時，會顯示清楚的提示；還沒有歌詞時會顯示歌名和歌手。

## 環境需求

- Windows 10 / 11
- Python 3.10 以上（開發時使用 Anaconda 的 Python 3.13：`D:\anaconda\python.exe`）
- [PySide6](https://pypi.org/project/PySide6/)

不需要安裝 winrt 之類的額外套件：程式會在背景啟動 Windows 內建的 PowerShell 來讀取播放資訊。

## 安裝

在專案資料夾中執行：

```powershell
D:\anaconda\python.exe -m pip install -r requirements.txt
```

（如果 PySide6 已經安裝好，可以跳過這一步。）

## 執行

### 方法一：雙擊 `run.bat`

會在背景啟動歌詞懸浮窗，不會出現黑色命令視窗。

### 方法二：在 VS Code 中執行

1. 用 VS Code 開啟這個專案資料夾。
2. 打開 `main.py`，按右上角的 ▷「執行」按鈕；
   或按 `F5`，選擇「執行歌詞懸浮窗」。

### 方法三：在終端機執行

```powershell
cd D:\PyProj\apple-music-lyrics-overlay
D:\anaconda\python.exe -m lyrics_overlay
```

## 使用方式

1. 先啟動歌詞懸浮窗，再在 Apple Music 播放歌曲。
2. 歌詞會出現在螢幕下方，切換到其他視窗時仍然看得到。
3. 想移動位置：按住歌詞視窗用滑鼠左鍵拖動。
4. 想結束：在歌詞視窗或系統匣圖示上按右鍵，選「結束」。

## 專案結構

```
apple-music-lyrics-overlay/
├─ main.py                    # 在 VS Code 按「執行」用的入口
├─ run.bat                    # 雙擊啟動（不顯示命令視窗）
├─ requirements.txt
├─ lyrics_overlay/
│  ├─ __main__.py             # 程式入口，避免重複開啟
│  ├─ overlay.py              # 歌詞視窗、繪製、右鍵選單、系統匣
│  ├─ media.py                # 讀取 Windows 正在播放的資訊
│  ├─ smtc_reader.ps1         # 背景 PowerShell：讀取 SMTC 並輸出 JSON
│  ├─ lyrics.py               # 從 LRCLIB 下載歌詞並快取
│  └─ lrc.py                  # 解析 LRC 時間軸歌詞
├─ cache/                     # 歌詞快取與視窗設定（不會上傳到 Git）
└─ .vscode/                   # VS Code 執行設定
```

## 已知限制

- 只在 Windows 上執行。
- Apple Music 回報的歌手欄位可能是「歌手 — 專輯」，程式會自動拆開。
- 歌詞同步程度取決於 LRCLIB 上的歌詞資料；不準時可以用右鍵選單調整提前／延後。
- 部分歌曲在 LRCLIB 上沒有歌詞。
- 歌詞資料來自 LRCLIB，版權屬於原作者。

## 授權

歌詞資料來自 [LRCLIB](https://lrclib.net)。
