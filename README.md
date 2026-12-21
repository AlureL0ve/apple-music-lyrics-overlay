# Apple Music 歌詞懸浮窗 / Apple Music Lyrics Overlay（apple-music-lyrics-overlay）

[繁體中文](#繁體中文) · [English](#english)

## 繁體中文

在 Windows 上播放 **Apple Music** 時，就算切換到其他視窗，也能在螢幕上看見同步歌詞的小工具。（這個工具是完全vibe coding的產物）

專案頁面：<https://github.com/Alurel0ve/apple-music-lyrics-overlay>

## 功能

- 無邊框、透明背景、永遠置頂的歌詞視窗。
- 目前這一句歌詞以大字顯示，上一句和後面兩句以較暗的字顯示。
- 文字可以加上描邊（預設開啟）。自動描邊時，淺色字配黑邊、深色字配白邊，在任何背景上都看得清楚。描邊可以關閉，也可以自選描邊顏色。
- 從 Windows 的「正在播放」資訊（SMTC）讀取 Apple Music 目前播放的歌曲、播放狀態和進度，**只讀取，不會控制或改變播放**。
- 從免費的 [LRCLIB](https://lrclib.net) 下載歌詞，顯示有時間軸的同步歌詞。
- 只有無時間軸歌詞的歌曲：顯示「專輯名、歌手、無時間軸」，不顯示歌詞內容。
- 沒有歌詞的曲目（包括純音樂）：顯示「專輯名、歌手、無歌詞」。
- 專輯名取自 Apple Music 的歌手欄位（格式為「歌手 — 專輯」）；如果沒有專輯名，第一行改顯示歌名。
- （可選）在歌詞下方置中顯示一行「專輯-歌名-藝人」。缺少的項目連同它的連字號會省略。歌曲沒有同步歌詞時，這一行會取代原本的專輯名和歌手兩行，顯示在「無時間軸」或「無歌詞」提示的上面。
- 歌詞檔存在程式旁邊的 `cache/lyrics/` 資料夾：從原始碼執行時在專案資料夾內，使用打包版時在 `LyricsOverlay.exe` 旁邊。**不會上傳到 Git**。程式開啟和結束時會清除這些歌詞檔，設定則會保留。快取不會放到 AppData 或暫存資料夾。
- 用滑鼠左鍵拖動視窗，位置會被記住。如果記住的位置在螢幕外（例如換了螢幕），會改用預設位置。
- （可選）拖動時依滑鼠位置吸附到螢幕邊緣或螢幕中央線。吸附時會有約 0.15 秒的短動畫。吸附強度可以設為 1～32 px，預設 8 px。
- 歌詞放不下時，懸浮窗會自動加高，文字放得下時再回到你設定的高度。你設定的高度不會被改掉。下方空間不夠時，會改為向上加高。
- **隱藏按鈕**：滑鼠移到懸浮窗上時，會出現四個細線小圖示：開關、鎖定、設定、關閉。預設在右上角，也可以改到右下角、右側直排或頂部置中。
- **設定視窗**：調整歌詞大小、懸浮窗大小、顏色、背景不透明度、語言等。設定視窗可以上下調整高度，並會記住高度；它會保持在歌詞懸浮窗的上面。
- **鎖定**：鎖定後滑鼠的點擊、拖動、右鍵都不會影響懸浮窗，防止誤觸。鎖定／解除鎖定的快捷鍵可以自訂。
- 介面語言可選繁體中文、简体中文或 English。
- 同時只能執行一個懸浮窗。已經在執行時再啟動一次，會用目前的語言顯示「歌詞懸浮窗已經在執行中」的提示，不會開啟第二個。
- 沒有播放音樂、找不到歌詞、歌詞下載失敗時，會顯示清楚的提示；還沒有歌詞時會顯示歌名和歌手。
- 所有設定（歌詞大小、懸浮窗大小、顏色、描邊、背景、位置、鎖定、快捷鍵、開關、歌詞時間、吸附、按鈕位置、語言等）都會自動儲存，下次開啟時保留。

## 操作方式

### 懸浮窗上的隱藏按鈕

平常看不到按鈕。把滑鼠移到歌詞懸浮窗上，會出現四個白色細線小圖示（「極簡線條」樣式，沒有背景和圓圈）。預設在右上角，由左到右為：

| 圖示 | 作用 |
| --- | --- |
| 眼睛圖示 | 歌詞顯示開關。按一下關閉歌詞，再按一下重新顯示。關閉時程式**不會結束**，歌詞仍在背景同步。 |
| 鎖頭圖示 | 鎖定懸浮窗。 |
| 菜單圖示 | 打開設定視窗。 |
| 叉號 | 關閉按鈕：按一下直接結束整個程式。 |

按鈕位置可以在設定視窗改為「右上角」（預設）、「右下角」、「右側直排」或「頂部置中」。

歌詞關閉後，把滑鼠移到懸浮窗原本的位置，會出現淡淡的背景和提示，開關也會出現，按一下即可重新開啟。也可以用系統匣圖示重新開啟。

### 鎖定與解除鎖定

- 鎖定：按懸浮窗上的鎖頭按鈕、在設定視窗勾選「鎖定」，或在系統匣選單選「鎖定」。
- 鎖定後，懸浮窗會變成「滑鼠穿透」，點擊會直接作用在下面的視窗，歌詞照常更新。
- 鎖定後，解鎖圖示**平常是隱藏的**。把滑鼠移到懸浮窗範圍內，並**往解鎖圖示的方向移動**，才會出現一個白色細線的開鎖圖示（沒有背景，也沒有文字）。滑鼠停下來約 1.5 秒後，或往其他方向移動、離開懸浮窗時，圖示會再次隱藏。
- 開鎖圖示是獨立的小視窗，鎖定時也不會穿透，出現時按一下就能解除鎖定。
- 其他解除鎖定的方式：
  - 按鍵盤上的鎖定快捷鍵（全域快捷鍵，鎖定和解除鎖定都會切換）。預設是 **Ctrl+Alt+Shift+L**，但如果你已經改過，會使用你儲存的快捷鍵。
  - 在系統匣（右下角）的歌詞圖示上按右鍵，選「解除鎖定」。
  - 打開設定視窗，取消勾選「鎖定」。
- 自訂快捷鍵：在設定視窗的快捷鍵欄位按一下，再按下想用的組合鍵。可以清除快捷鍵，清除後就沒有鎖定快捷鍵。

### 設定視窗

打開方式：按懸浮窗上的菜單圖示、在懸浮窗或系統匣圖示上按右鍵選「設定…」，或用滑鼠左鍵點一下系統匣圖示。

設定視窗的高度可以拖動邊緣調整，關閉後會記住這個高度。設定視窗會保持在歌詞懸浮窗的上面。

可以調整：
- 顯示歌詞（開關）
- 鎖定
- 語言：繁體中文、简体中文、English
- 歌詞大小（50%～300%）：只改變歌詞文字大小，不改變視窗大小
- 懸浮窗寬度、懸浮窗高度：只改變視窗大小，不改變歌詞文字大小。視窗比文字窄時，歌詞會自動換行。高度不夠時，懸浮窗會暫時自動加高，放得下後回到你設定的高度
- 「懸浮窗大小跟隨歌詞大小」（預設關閉）：開啟後，懸浮窗大小會跟著歌詞大小一起縮放，這時不能另外調整懸浮窗寬度和高度
- 歌詞大小、懸浮窗大小、背景不透明度和吸附強度都可以用同一種控制方式調整：拖動滑桿、按「−」、直接輸入數字，或按「＋」。歌詞大小和不透明度每次調整 5%，懸浮窗寬度和高度每次調整 10 px，吸附強度每次調整 1 px
- 歌詞顏色（常用顏色或自選顏色）。顏色視窗裡可以勾選「文字描邊」，並自選描邊顏色；不自選時使用自動描邊顏色
- 背景不透明度（0% 完全透明～100% 完全不透明）和背景顏色
- 按鈕位置：右上角、右下角、右側直排、頂部置中
- 拖動時吸附螢幕邊緣和中央（可選），以及吸附強度（1～32 px，預設 8 px）。吸附依滑鼠位置判斷，水平和垂直方向各自判斷
- 在歌詞下方顯示一行「專輯-歌名-藝人」（可選）
- 鎖定快捷鍵（可自訂）
- 歌詞時間提前／延後 0.5 秒
- 移回螢幕底部中央、恢復預設外觀
- 「開啟專案資料夾」和「開啟快取資料夾」

關閉設定視窗不會結束懸浮窗。

### 系統匣圖示（右下角）

- 左鍵點一下：打開設定視窗。
- 左鍵點兩下：切換歌詞顯示開關。
- 右鍵：顯示選單（顯示歌詞、鎖定／解除鎖定、設定、歌詞時間、移回底部中央、結束）。

### 結束程式

在懸浮窗（未鎖定時）或系統匣圖示上按右鍵，選「結束」。也可以按懸浮窗上的叉號。

## 環境需求

- Windows 10 / 11
- Python 3.10 以上（開發時使用 Anaconda 的 Python 3.13：`D:\anaconda\python.exe`）
- [PySide6](https://pypi.org/project/PySide6/)

不需要安裝 winrt 之類的額外套件。程式會在背景執行內建的原生讀取程式 `smtc_reader.exe` 來讀取播放資訊；如果它無法執行，會改用 Windows 內建的 PowerShell。

## 安裝

在專案資料夾中執行：

```powershell
D:\anaconda\python.exe -m pip install -r requirements.txt
```

（如果 PySide6 已經安裝好，可以跳過這一步。）

## 執行

### 打包版：不用安裝 Python

1. 到專案的 GitHub Releases 頁面下載 `LyricsOverlay-windows.zip`：<https://github.com/Alurel0ve/apple-music-lyrics-overlay/releases>
2. 把 zip 解壓縮到一個可以寫入的資料夾，例如 `D:\LyricsOverlay`。不要直接在 zip 裡執行。
3. 打開解壓後的 `LyricsOverlay` 資料夾，雙擊 `LyricsOverlay.exe`。不會出現黑色命令視窗，也不需要安裝 Python。
4. 第一次啟動後，程式會在 `LyricsOverlay.exe` 旁邊建立 `cache` 資料夾，用來保存設定。請保留 `_internal` 資料夾，程式需要它。

如果 Windows 顯示 SmartScreen 提示，確認檔案來自這個專案後，可以選「其他資訊」，再選「仍要執行」。

### 從原始碼執行

#### 方法一：雙擊捷徑「Lyrics Overlay」

專案資料夾裡的 `Lyrics Overlay.lnk` 雙擊即可啟動，不會出現黑色命令視窗。它和 `run.bat` 一樣，用 pythonw 從專案資料夾啟動。這個捷徑裡寫的是這台電腦的絕對路徑，只適合這台電腦使用，不會放進打包版。

### 方法二：雙擊 `run.bat`

會在背景啟動歌詞懸浮窗，不會出現黑色命令視窗。

### 方法三：在 VS Code 中執行

1. 用 VS Code 開啟這個專案資料夾。
2. 打開 `main.py`，按右上角的 ▷「執行」按鈕；
   或按 `F5`，選擇「執行歌詞懸浮窗」。

### 方法四：在終端機執行

```powershell
cd D:\PyProj\apple-music-lyrics-overlay
D:\anaconda\python.exe -m lyrics_overlay
```

懸浮窗已經在執行時，再啟動一次只會顯示提示，不會開啟第二個。

## 專案結構

```
apple-music-lyrics-overlay/
├─ main.py                    # 在 VS Code 按「執行」用的入口
├─ run.bat                    # 雙擊啟動（不顯示命令視窗）
├─ Lyrics Overlay.lnk              # 雙擊啟動的捷徑（不顯示命令視窗）
├─ lyrics_overlay.ico         # 捷徑使用的圖示
├─ requirements.txt
├─ README.md                  # 中英雙語說明
├─ releases/                  # 打包好的 LyricsOverlay-windows.zip
├─ lyrics_overlay/
│  ├─ __main__.py             # 程式入口，避免重複開啟
│  ├─ overlay.py              # 歌詞視窗、繪製、隱藏按鈕、右鍵選單、系統匣、快捷鍵
│  ├─ settings_dialog.py      # 設定視窗
│  ├─ i18n.py                 # 介面文字：繁體中文、简体中文、English
│  ├─ media.py                # 讀取 Windows 正在播放的資訊
│  ├─ smtc_reader.exe         # 原生讀取程式：讀取 SMTC 並輸出 JSON
│  ├─ smtc_reader.cpp         # smtc_reader.exe 的原始碼
│  ├─ smtc_reader.ps1         # 備用的背景 PowerShell：讀取 SMTC 並輸出 JSON
│  ├─ paths.py                # 決定程式資料夾；打包版使用 exe 旁邊的資料夾
│  ├─ lyrics.py               # 從 LRCLIB 下載歌詞並快取
│  └─ lrc.py                  # 解析 LRC 時間軸歌詞
├─ cache/                     # 歌詞快取與設定（歌詞檔會在開啟和結束時清除；不會上傳到 Git）
└─ .vscode/                   # VS Code 執行設定
```

## 已知限制

- 只在 Windows 上執行。
- 如果鎖定快捷鍵已被其他程式註冊，快捷鍵會無法使用，這時請用系統匣圖示解除鎖定，或在設定視窗改用其他快捷鍵。
- Apple Music 回報的歌手欄位可能是「歌手 — 專輯」，程式會自動拆開。
- 歌詞同步程度取決於 LRCLIB 上的歌詞資料；不準時可以調整提前／延後。
- 部分歌曲在 LRCLIB 上沒有歌詞。
- 歌詞資料來自 LRCLIB，版權屬於原作者。

---

## English

A small Windows tool that keeps synced lyrics on screen while **Apple Music** is playing, even after you switch to another window. (this is a full vibe coding project)

Project page: <https://github.com/Alurel0ve/apple-music-lyrics-overlay>

## Features

- A borderless lyrics window with a transparent background that always stays on top.
- The current lyric line is shown in large text. The previous line and the next two lines are shown in dimmer text.
- The text can have an outline (on by default). With the automatic outline, light text has a black outline and dark text has a white outline, so it stays readable on any background. The outline can be turned off, and you can choose a custom outline colour.
- Reads the song, playback state, and progress of the current Apple Music track from the Windows "now playing" information (SMTC). It **only reads this information and never controls or changes playback**.
- Downloads lyrics from the free [LRCLIB](https://lrclib.net) service and shows synced lyrics that have timing information.
- For songs that only have lyrics without timing: shows "album name, artist, no timeline" and does not show the lyric text.
- For tracks with no lyrics, including instrumental tracks: shows "album name, artist, no lyrics".
- The album name comes from the artist field reported by Apple Music, which uses the format "artist — album". If there is no album name, the first line shows the song title instead.
- Optional: a centred line below the lyrics in the form "album-title-artist". A missing item is left out together with its hyphen. When a song has no synced lyrics, this line replaces the usual album and artist lines and appears above the "no timeline" or "no lyrics" message.
- Lyric files are stored in the `cache/lyrics/` folder next to the program: inside the project folder when running from source, and next to `LyricsOverlay.exe` in the packaged version. They are **not uploaded to Git**. These lyric files are cleared when the program starts and when it closes. Settings are kept. The cache is not placed in AppData or a temporary folder.
- Drag the window with the left mouse button. Its position is remembered. If the remembered position is off-screen, for example after changing monitors, the default position is used.
- Optional: while dragging, the window snaps to a screen edge or to a centre line of the screen, based on the mouse position. Snapping has a short animation of about 0.15 seconds. The snap strength can be set from 1 to 32 px, and the default is 8 px.
- If the lyrics do not fit, the overlay grows taller automatically, and it returns to the height you chose once the text fits again. The height you chose is not changed. If there is not enough room below, the overlay grows upward instead.
- **Hidden buttons**: when the mouse moves over the overlay, four small thin-line icons appear: toggle, lock, settings, and close. By default they are in the top-right corner. They can also be placed in the bottom-right corner, in a vertical line on the right side, or centred at the top.
- **Settings window**: adjust the lyric size, overlay size, colours, background opacity, language, and more. The height of the settings window can be resized, and that height is remembered. The settings window stays above the lyrics overlay.
- **Lock**: when locked, mouse clicks, drags, and right-clicks do not affect the overlay, which prevents accidental changes. The shortcut for locking and unlocking can be customised.
- The interface language can be 繁體中文, 简体中文, or English.
- Only one overlay can run at a time. If you start it again while it is already running, a message saying that the lyrics overlay is already running is shown in the current language, and a second overlay is not opened.
- Clear messages are shown when no music is playing, when lyrics cannot be found, or when lyrics fail to download. Before lyrics are available, the song title and artist are shown.
- All settings are saved automatically and kept the next time the program starts, including lyric size, overlay size, colours, outline, background, position, lock, shortcut, the lyrics toggle, lyric timing, snapping, button position, and language.

## How to use

### Hidden buttons on the overlay

The buttons are normally hidden. Move the mouse over the lyrics overlay, and four small white thin-line icons appear. They use the "minimal line" style, with no background and no circles. By default they are in the top-right corner. From left to right, they are:

| Icon | Action |
| --- | --- |
| Eye icon | Turns the lyrics display on or off. Click once to hide the lyrics, and click again to show them. The program **does not quit** when the lyrics are hidden, and the lyrics keep syncing in the background. |
| Lock icon | Locks the overlay. |
| Menu icon | Opens the settings window. |
| Cross icon | Close button: click once to quit the whole program. |

In the settings window, the button position can be changed to "Top right" (default), "Bottom right", "Right side, vertical", or "Top centre".

After the lyrics are turned off, move the mouse to where the overlay was. A faint background and a hint appear, and the toggle appears. Click it to turn the lyrics back on. You can also turn them back on from the system tray icon.

### Locking and unlocking

- To lock: click the lock button on the overlay, tick "Lock" in the settings window, or choose "Lock" from the system tray menu.
- When locked, the overlay lets mouse input pass through. Clicks go to the window underneath, and the lyrics keep updating.
- When locked, the unlock icon is **normally hidden**. Move the mouse into the overlay and **towards the unlock icon**, and a white thin-line unlocked-lock icon appears, with no background and no text. The icon hides again after the mouse stays still for about 1.5 seconds, or when the mouse moves in another direction or leaves the overlay.
- The unlock icon is a separate small window. It does not let clicks pass through, even when the overlay is locked, so click it when it appears to unlock.
- Other ways to unlock:
  - Press the lock shortcut on the keyboard. This global shortcut switches between locked and unlocked. The default is **Ctrl+Alt+Shift+L**, but if you have changed it, your saved shortcut is used.
  - Right-click the lyrics icon in the system tray, at the bottom-right of the screen, and choose "Unlock".
  - Open the settings window and untick "Lock".
- To customise the shortcut: click the shortcut field in the settings window, then press the key combination you want. The shortcut can be cleared, and then there is no lock shortcut.

### Settings window

To open it: click the menu icon on the overlay, right-click the overlay or the system tray icon and choose "Settings…", or left-click the system tray icon.

The height of the settings window can be changed by dragging its edge, and the height is remembered after it is closed. The settings window stays above the lyrics overlay.

You can adjust:
- Show lyrics (on or off)
- Lock
- Language: 繁體中文, 简体中文, English
- Lyric size (50% to 300%): changes only the size of the lyric text, not the window size
- Overlay width and overlay height: change only the window size, not the lyric text size. If the window is narrower than the text, the lyrics wrap automatically. If the height is not enough, the overlay temporarily grows taller, and it returns to the height you chose once the text fits
- "Overlay size follows lyrics size" (off by default): when this is on, the overlay size scales together with the lyric size, and the overlay width and height cannot be adjusted separately
- Lyric size, overlay size, background opacity, and snap strength use the same controls: drag the slider, click "−", type a number, or click "＋". Lyric size and opacity change by 5% each time, overlay width and height change by 10 px each time, and snap strength changes by 1 px each time
- Lyric colour (common colours or a custom colour). In the colour dialog you can tick "Text outline" and choose a custom outline colour. If you do not choose one, the automatic outline colour is used
- Background opacity (0% fully transparent to 100% fully opaque) and background colour
- Button position: top right, bottom right, right side vertical, or top centre
- Snapping to screen edges and the centre while dragging (optional), and the snap strength (1 to 32 px, default 8 px). Snapping is based on the mouse position, and the horizontal and vertical directions are checked separately
- Show a line "album-title-artist" below the lyrics (optional)
- Lock shortcut (customisable)
- Move the lyric timing earlier or later by 0.5 seconds
- Move the overlay back to the bottom centre of the screen, and restore the default appearance
- "Open project folder" and "Open cache folder"

Closing the settings window does not close the overlay.

### System tray icon (bottom-right)

- Left-click once: opens the settings window.
- Left-click twice: turns the lyrics display on or off.
- Right-click: shows a menu with Show lyrics, Lock/Unlock, Settings, lyric timing, Move back to bottom centre, and Quit.

### Quitting

Right-click the overlay, while it is unlocked, or the system tray icon, and choose "Quit". You can also click the cross icon on the overlay.

## Requirements

- Windows 10 / 11
- Python 3.10 or later (developed with Anaconda Python 3.13: `D:\anaconda\python.exe`)
- [PySide6](https://pypi.org/project/PySide6/)

No extra packages such as winrt are needed. The program runs the built-in native reader `smtc_reader.exe` in the background to read the playback information. If that reader cannot run, it uses the PowerShell that comes with Windows instead.

## Installation

Run this in the project folder:

```powershell
D:\anaconda\python.exe -m pip install -r requirements.txt
```

(If PySide6 is already installed, you can skip this step.)

## Running

### Packaged version: no Python installation needed

1. Download `LyricsOverlay-windows.zip` from the project's GitHub Releases page: <https://github.com/Alurel0ve/apple-music-lyrics-overlay/releases>
2. Extract the zip to a folder you can write to, for example `D:\LyricsOverlay`. Do not run it from inside the zip.
3. Open the extracted `LyricsOverlay` folder and double-click `LyricsOverlay.exe`. No black command window opens, and Python is not required.
4. After the first start, the program creates a `cache` folder next to `LyricsOverlay.exe` to save settings. Keep the `_internal` folder, because the program needs it.

If Windows shows a SmartScreen warning, and you have confirmed that the file comes from this project, choose "More info" and then "Run anyway".

### Running from source

#### Method 1: double-click the shortcut "Lyrics Overlay"

Double-click `Lyrics Overlay.lnk` in the project folder to start the overlay, without opening a black command window. Like `run.bat`, it starts pythonw from the project folder. This shortcut contains absolute paths from this computer, so it only works on this computer, and it is not included in the packaged version.

### Method 2: double-click `run.bat`

This starts the lyrics overlay in the background, without opening a black command window.

### Method 3: run it from VS Code

1. Open this project folder in VS Code.
2. Open `main.py` and click the ▷ "Run" button in the top-right corner,
   or press `F5` and choose "執行歌詞懸浮窗".

### Method 4: run it from a terminal

```powershell
cd D:\PyProj\apple-music-lyrics-overlay
D:\anaconda\python.exe -m lyrics_overlay
```

If the overlay is already running, starting it again only shows a message and does not open a second overlay.

## Project structure

```
apple-music-lyrics-overlay/
├─ main.py                    # Entry point used by the Run button in VS Code
├─ run.bat                    # Double-click to start, without showing a command window
├─ Lyrics Overlay.lnk              # Shortcut to double-click to start, without showing a command window
├─ lyrics_overlay.ico         # Icon used by the shortcut
├─ requirements.txt
├─ README.md                  # Bilingual documentation, Traditional Chinese and English
├─ releases/                  # Packaged LyricsOverlay-windows.zip
├─ lyrics_overlay/
│  ├─ __main__.py             # Program entry point; prevents opening it twice
│  ├─ overlay.py              # Lyrics window, drawing, hidden buttons, right-click menu, system tray, shortcuts
│  ├─ settings_dialog.py      # Settings window
│  ├─ i18n.py                 # Interface text: Traditional Chinese, Simplified Chinese, English
│  ├─ media.py                # Reads the Windows now-playing information
│  ├─ smtc_reader.exe         # Native reader: reads SMTC and outputs JSON
│  ├─ smtc_reader.cpp         # Source code of smtc_reader.exe
│  ├─ smtc_reader.ps1         # Fallback background PowerShell: reads SMTC and outputs JSON
│  ├─ paths.py                # Chooses the program folder; the packaged version uses the folder next to the exe
│  ├─ lyrics.py               # Downloads lyrics from LRCLIB and caches them
│  └─ lrc.py                  # Parses LRC timed lyrics
├─ cache/                     # Lyrics cache and settings (lyric files are cleared on start and close; not uploaded to Git)
└─ .vscode/                   # VS Code run settings
```

## Known limitations

- It runs only on Windows.
- If the lock shortcut is already registered by another program, the shortcut will not work. In that case, use the system tray icon to unlock, or choose another shortcut in the settings window.
- The artist field reported by Apple Music may be "artist — album". The program separates them automatically.
- How well the lyrics stay in sync depends on the lyric data on LRCLIB. If it is off, adjust the earlier/later timing.
- Some songs have no lyrics on LRCLIB.
- Lyric data comes from LRCLIB, and the copyright belongs to the original authors.
