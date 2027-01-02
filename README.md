# Apple Music 歌詞懸浮窗 / Apple Music Lyrics Overlay（apple-music-lyrics-overlay）

[繁體中文](#繁體中文) · [English](#english)

## 繁體中文

在 Windows 上播放 **Apple Music** 時，就算切換到其他視窗，也能在螢幕上看見同步歌詞的小工具。（這個工具是完全vibe coding的產物）

專案頁面：<https://github.com/Alurel0ve/apple-music-lyrics-overlay>

### 前置軟體：Ampify

這個懸浮窗需要先安裝 **[Ampify](https://github.com/Shirowwww/ampify)**，並啟用本專案附帶的 **lyrics-bridge** 擴充功能。Ampify 會在 Apple Music 內部讀取目前歌曲的歌詞，lyrics-bridge 再把歌詞寫到 `%USERPROFILE%\Ampify\output\lyrics-bridge\lyrics.json`，懸浮窗讀取這個檔案。這樣不必按 Apple Music 的歌詞按鈕，懸浮窗也不會再打開歌詞面板，所以 Apple Music 可以一直保持最小化，載入歌詞時不會被懸浮窗彈出來。

1. 安裝 Ampify。先關閉 Apple Music，再在 PowerShell 執行 Ampify 官方的安裝指令：

   ```powershell
   irm https://raw.githubusercontent.com/Shirowwww/ampify/main/scripts/install.ps1 | iex
   ```

   也可以從 [Ampify 的 Releases](https://github.com/Shirowwww/ampify/releases/latest) 下載。安裝後照平常的方式開啟 Apple Music，Ampify 會一起載入。
2. 找到 `lyrics-bridge` 資料夾。從原始碼使用時，它在本專案的 `ampify-extension\lyrics-bridge`；使用打包版時，它在解壓後的 `LyricsOverlay\ampify-extension\lyrics-bridge`。
3. 把整個 `lyrics-bridge` 資料夾複製到 `%USERPROFILE%\Ampify\extensions\`，確認裡面有 `main.js` 和 `manifest.json`。
4. 啟用這個擴充功能，在 PowerShell 執行：

   ```powershell
   & "$env:LOCALAPPDATA\Programs\Ampify\ampify.exe" extension enable lyrics-bridge
   & "$env:LOCALAPPDATA\Programs\Ampify\ampify.exe" apply
   ```

   如果 Apple Music 當時開著，關閉後再重新開啟，讓擴充功能載入。
5. 播放一首歌後，確認 `%USERPROFILE%\Ampify\output\lyrics-bridge\lyrics.json` 已經出現，再啟動懸浮窗。

### 歌詞從哪裡來

1. **先讀 Ampify 的 lyrics-bridge 寫出的歌詞。** 懸浮窗會確認這份檔案的歌名和藝人與目前播放的歌相符，才使用它。
2. **Ampify 沒有這首歌的歌詞時，改讀 Apple Music 留在本機的歌詞。** Apple Music for Windows 播放歌曲時，可能把歌詞留在本機的快取資料夾（`%LOCALAPPDATA%\Packages\AppleInc.AppleMusicWin_*\AC\INetCache`，檔名以 `syllable-lyrics` 或 `ttmlLyrics` 開頭）。懸浮窗只讀取這些檔案，不會修改或刪除它們。
3. **前兩者都沒有這首歌的歌詞時，改查 [LRCLIB](https://lrclib.net)。** LRCLIB 的結果會存在歌詞快取資料夾，同一首歌再次播放時可以直接使用。
4. **三者都沒有歌詞時**，顯示專輯、藝人，以及「無歌詞」。

其他情況：

- 如果先顯示了 LRCLIB 的歌詞，之後 Ampify 或 Apple Music 才寫入這首歌的歌詞，懸浮窗大約每 2 秒檢查一次，找到後會改用 Ampify 或 Apple Music 的歌詞。
- Apple Music 的歌詞檔裡沒有歌名，只有 Apple 的目錄編號。程式會用 Apple 的公開查詢（iTunes lookup）查出這個編號是哪首歌，再和正在播放的歌比對。這一步需要網路。只要確認是同一首歌，即使歌詞時間軸在歌曲結束前就結束，也會使用這份歌詞。
- 查不到編號時，只有歌詞的長度對得上、而且沒有其他相近的檔案，才會採用那份歌詞，避免套用別首歌的歌詞。
- 歌詞只有文字、沒有時間軸時，顯示專輯、藝人，以及「無時間軸」，不顯示歌詞內容。純音樂也顯示「無歌詞」。
- 沒有專輯名稱時，第一行改顯示歌名。

### 功能

- 無邊框、透明背景、永遠置頂的歌詞視窗。切換到其他視窗後，歌詞仍然看得見。
- 目前這一句歌詞以大字顯示，上一句和後面兩句以較暗的字顯示。
- 歌詞文字預設有描邊。自動描邊時，淺色字配黑邊、深色字配白邊。描邊可以關閉，也可以自選顏色。
- 從 Windows 的「正在播放」資訊（SMTC）讀取 Apple Music 目前的歌曲、播放狀態和進度。
- **播放控制**：懸浮窗底部置中有上一首、播放／暫停、下一首三個按鈕。滑鼠移到懸浮窗上時出現；鎖定時，滑鼠移到懸浮窗上也會出現，而且可以使用。
- **開機時自動啟動**：可以在設定視窗勾選，也可以在右鍵選單裡開啟。程式會在目前使用者的「啟動」資料夾放一個捷徑，不需要系統管理員權限。
- **自訂歌詞快取位置**：可以在設定視窗選擇歌詞快取資料夾，也可以恢復預設位置。選擇的資料夾不能使用時，會改用預設位置。
- 歌詞快取的預設位置是程式旁邊的 `cache/lyrics/`：從原始碼執行時在專案資料夾內，使用打包版時在 `LyricsOverlay.exe` 旁邊。歌詞檔會在程式開啟和結束時清除，設定則會保留。在自訂的資料夾裡，只會清除這個程式寫入的歌詞檔。
- 用滑鼠左鍵拖動視窗，位置會被記住。記住的位置在螢幕外時，改用預設位置。
- 拖動時可以吸附到螢幕邊緣或螢幕中央線（預設開啟），吸附時有短暫的動畫。吸附強度可以設為 1～32 px，預設 8 px。
- 歌詞放不下時，懸浮窗會自動加高，放得下後回到你設定的高度。下方空間不夠時，改為向上加高。
- 滑鼠移到懸浮窗上時，會出現四個細線小圖示：歌詞開關、鎖定、設定、關閉。預設在右上角，也可以改到右下角、右側直排或頂部置中。
- 鎖定後，滑鼠的點擊、拖動、右鍵會穿過懸浮窗，防止誤觸。鎖定／解除鎖定的快捷鍵可以自訂，預設是 **Ctrl+Alt+Shift+L**。
- 介面語言可選繁體中文、简体中文或 English，預設是 English。
- 同時只能執行一個懸浮窗。已經在執行時再啟動一次，會顯示「歌詞懸浮窗已經在執行中」，不會開啟第二個。
- 沒有播放音樂、找不到歌詞或下載失敗時，會顯示提示。
- 設定會自動儲存，下次開啟時保留。

### 操作方式

#### 懸浮窗上的按鈕

平常看不到按鈕。把滑鼠移到歌詞懸浮窗上，會出現白色細線小圖示。右上角（預設位置）的四個圖示，由左到右為：

| 圖示 | 作用 |
| --- | --- |
| 眼睛圖示 | 開啟或關閉歌詞顯示。關閉時程式不會結束，歌詞仍在背景同步。 |
| 鎖頭圖示 | 鎖定懸浮窗。 |
| 菜單圖示 | 打開設定視窗。 |
| 叉號 | 結束整個程式。 |

底部置中的三個圖示是上一首、播放／暫停、下一首。

歌詞關閉後，把滑鼠移到懸浮窗原本的位置，會出現淡淡的背景和提示，按開關即可重新開啟。也可以用系統匣圖示重新開啟。

#### 鎖定與解除鎖定

- 鎖定：按懸浮窗上的鎖頭圖示、在設定視窗勾選「鎖定」，或在系統匣選單選「鎖定」。
- 鎖定後，點擊會作用在下面的視窗，歌詞照常更新，播放控制仍然可以使用。
- 鎖定後，開鎖圖示平常是隱藏的。把滑鼠移到懸浮窗上並往開鎖圖示的方向移動，才會出現。按一下即可解除鎖定。
- 其他解除鎖定的方式：按鎖定快捷鍵、在系統匣圖示上按右鍵選「解除鎖定」，或在設定視窗取消勾選「鎖定」。
- 自訂快捷鍵：在設定視窗的快捷鍵欄位按一下，再按下想用的組合鍵。也可以清除快捷鍵。

#### 右鍵選單

在未鎖定的懸浮窗或系統匣圖示上按右鍵，可以選擇：顯示歌詞、鎖定／解除鎖定、設定、歌詞提前或延後 0.5 秒、重設歌詞時間、移回螢幕底部中央、開機時自動啟動、結束。

#### 設定視窗

打開方式：按懸浮窗上的菜單圖示、在右鍵選單選「設定…」，或用滑鼠左鍵點一下系統匣圖示。

可以調整：

- 顯示歌詞、鎖定、開機時自動啟動
- 語言：繁體中文、简体中文、English
- 歌詞大小（50%～300%）
- 懸浮窗寬度和高度。「懸浮窗大小跟隨歌詞大小」開啟後，懸浮窗會跟著歌詞大小縮放
- 歌詞顏色、文字描邊和描邊顏色
- 背景不透明度（0%～100%）和背景顏色
- 按鈕位置：右上角、右下角、右側直排、頂部置中
- 拖動時吸附螢幕邊緣和中央，以及吸附強度
- 在歌詞下方顯示一行「專輯-歌名-藝人」
- 鎖定快捷鍵
- 歌詞時間提前／延後 0.5 秒
- 歌詞快取位置
- 移回螢幕底部中央、恢復預設外觀、開啟專案資料夾、開啟快取資料夾

歌詞大小、懸浮窗大小、背景不透明度和吸附強度都可以拖動滑桿、按「−」、直接輸入數字，或按「＋」。設定視窗的高度可以調整，並會記住。關閉設定視窗不會結束懸浮窗。

#### 系統匣圖示

- 左鍵點一下：打開設定視窗。
- 左鍵點兩下：開啟或關閉歌詞顯示。
- 右鍵：顯示選單。

#### 結束程式

按懸浮窗上的叉號，或在右鍵選單選「結束」。

### 使用打包版

1. 到 [Releases](https://github.com/Alurel0ve/apple-music-lyrics-overlay/releases) 下載 `LyricsOverlay-windows.zip`。
2. 把 zip 解壓縮到可以寫入的資料夾。不要直接在 zip 裡執行。
3. 打開解壓後的 `LyricsOverlay` 資料夾，雙擊 `LyricsOverlay.exe`。不需要安裝 Python。請保留 `_internal` 資料夾。
4. 使用前請先安裝 Ampify 並啟用 `lyrics-bridge`，步驟見上方「前置軟體：Ampify」。擴充功能在解壓後的 `LyricsOverlay\ampify-extension\lyrics-bridge`。

如果 Windows 顯示 SmartScreen 提示，確認檔案來自這個專案後，可以選「其他資訊」，再選「仍要執行」。

### 從原始碼執行

- Windows 10 / 11，Python 3.10 以上，以及 [PySide6](https://pypi.org/project/PySide6/)。

```powershell
D:\anaconda\python.exe -m pip install -r requirements.txt
D:\anaconda\python.exe -m lyrics_overlay
```

也可以雙擊 `run.bat`，或在 VS Code 中執行 `main.py`。

使用前請先安裝 Ampify 並啟用 `lyrics-bridge`，步驟見上方「前置軟體：Ampify」。擴充功能在 `ampify-extension\lyrics-bridge`。

播放資訊由內建的 `smtc_reader.exe` 讀取；如果它無法執行，會改用 Windows 內建的 PowerShell。

### 專案結構

```
apple-music-lyrics-overlay/
├─ main.py                    # 在 VS Code 執行用的入口
├─ run.bat                    # 雙擊啟動（不顯示命令視窗）
├─ lyrics_overlay.ico         # 圖示
├─ requirements.txt
├─ README.md
├─ ampify-extension/
│  └─ lyrics-bridge/          # Ampify 擴充功能，把 Apple Music 的歌詞寫成檔案
│     ├─ main.js
│     └─ manifest.json
└─ lyrics_overlay/
   ├─ __main__.py             # 程式入口，避免重複開啟
   ├─ overlay.py              # 歌詞視窗、按鈕、播放控制、右鍵選單、系統匣、快捷鍵
   ├─ settings_dialog.py      # 設定視窗
   ├─ i18n.py                 # 介面文字
   ├─ media.py                # 讀取 Windows 正在播放的資訊，並送出播放控制
   ├─ smtc_reader.exe         # 原生讀取程式
   ├─ smtc_reader.cpp         # smtc_reader.exe 的原始碼
   ├─ smtc_reader.ps1         # 備用的 PowerShell 讀取程式
   ├─ ampify_lyrics.py        # 讀取 Ampify lyrics-bridge 寫出的歌詞
   ├─ apple_lyrics.py         # 讀取 Apple Music 留在本機的歌詞
   ├─ apple_lyrics_load.py    # 舊的歌詞面板載入方式，目前不再使用
   ├─ lyrics.py               # LRCLIB 下載與快取，以及 Apple Music 本機歌詞
   ├─ lrc.py                  # 解析 LRC 時間軸歌詞
   ├─ autostart.py            # 開機時自動啟動
   └─ paths.py                # 決定程式資料夾
```

### 已知限制

- 只在 Windows 上執行。
- 要穩定取得 Apple Music 自己的歌詞，需要安裝 Ampify 並啟用 lyrics-bridge。沒有 Ampify 時，懸浮窗只能讀 Apple Music 已經留在本機的歌詞，或改用 LRCLIB。
- Apple Music 也可能清掉它留在本機的歌詞快取檔。
- Ampify 會載入 Apple Music 內部，並使用 Apple Music 未公開的內部介面。Apple Music 或 Ampify 更新後，歌詞橋接可能暫時失效。
- 確認 Apple Music 歌詞屬於哪首歌時，需要能連上 Apple 的公開查詢。
- 如果鎖定快捷鍵已被其他程式使用，快捷鍵會無法使用。這時可以用系統匣圖示解除鎖定，或改用其他快捷鍵。
- 歌詞同步程度取決於歌詞資料本身；不準時可以調整提前／延後。
- 歌詞的版權屬於原作者。

---

## English

A small Windows tool that keeps synced lyrics on screen while **Apple Music** is playing, even after you switch to another window. (this is a full vibe coding project)

Project page: <https://github.com/Alurel0ve/apple-music-lyrics-overlay>

### Prerequisite: Ampify

Before using this overlay, install **[Ampify](https://github.com/Shirowwww/ampify)** and enable the **lyrics-bridge** extension included in this project. Ampify reads the current song's lyrics inside Apple Music, and lyrics-bridge writes them to `%USERPROFILE%\Ampify\output\lyrics-bridge\lyrics.json`. The overlay reads that file. You do not need to press Apple Music's lyrics button, and the overlay no longer opens the lyrics panel, so Apple Music can stay minimized and is not popped up by the overlay while lyrics load.

1. Install Ampify. Close Apple Music, then run Ampify's official install command in PowerShell:

   ```powershell
   irm https://raw.githubusercontent.com/Shirowwww/ampify/main/scripts/install.ps1 | iex
   ```

   You can also download it from [Ampify releases](https://github.com/Shirowwww/ampify/releases/latest). After installing, open Apple Music as usual. Ampify loads with it.
2. Find the `lyrics-bridge` folder. When running from source, it is `ampify-extension\lyrics-bridge` in this project. In the packaged version, it is `LyricsOverlay\ampify-extension\lyrics-bridge` after extraction.
3. Copy the whole `lyrics-bridge` folder to `%USERPROFILE%\Ampify\extensions\`, and make sure it contains `main.js` and `manifest.json`.
4. Enable the extension. In PowerShell, run:

   ```powershell
   & "$env:LOCALAPPDATA\Programs\Ampify\ampify.exe" extension enable lyrics-bridge
   & "$env:LOCALAPPDATA\Programs\Ampify\ampify.exe" apply
   ```

   If Apple Music is open, close it and open it again so the extension loads.
5. Play a song, confirm that `%USERPROFILE%\Ampify\output\lyrics-bridge\lyrics.json` has appeared, and then start the overlay.

### Where the lyrics come from

1. **Lyrics written by Ampify's lyrics-bridge extension are read first.** The overlay uses this file only when its title and artist match the song that is playing.
2. **If Ampify has no lyrics for the song, lyrics that Apple Music has cached locally are read next.** While Apple Music for Windows plays a song, it may leave the lyrics in a local cache folder (`%LOCALAPPDATA%\Packages\AppleInc.AppleMusicWin_*\AC\INetCache`, in files whose names start with `syllable-lyrics` or `ttmlLyrics`). The overlay only reads these files. It never changes or deletes them.
3. **If neither of those has lyrics for the song, [LRCLIB](https://lrclib.net) is checked instead.** LRCLIB results are stored in the lyrics cache folder, so the same song can be reused later.
4. **If none of the three has lyrics**, the overlay shows the album, the artist, and "No lyrics".

Other cases:

- If LRCLIB lyrics are already shown and Ampify or Apple Music writes this song's lyrics later, the overlay checks about every 2 seconds and switches to the Ampify or Apple Music lyrics when it finds them.
- Apple Music's lyric files contain an Apple catalog id, not the song title. The program looks up that id with Apple's public iTunes lookup service and compares the result with the song that is playing. This step needs the internet. Once the song is confirmed, the lyrics are used even if the lyric timeline ends before the song ends.
- If the id cannot be looked up, a file is used only when its length matches and no other file is a similar match, so another song's lyrics are not applied.
- If the lyrics have text but no timeline, the overlay shows the album, the artist, and "No timeline", and does not show the lyric text. Instrumental tracks show "No lyrics".
- If there is no album name, the first line shows the song title instead.

### Features

- A borderless lyrics window with a transparent background that always stays on top. The lyrics stay visible after you switch to another window.
- The current lyric line is shown in large text. The previous line and the next two lines are shown in dimmer text.
- Lyric text has an outline by default. With the automatic outline, light text has a black outline and dark text has a white outline. The outline can be turned off, and its colour can be chosen.
- Reads the current Apple Music song, playback state, and progress from the Windows "now playing" information (SMTC).
- **Playback controls**: previous, play/pause, and next, centred at the bottom of the overlay. They appear when the mouse is over the overlay, including while the overlay is locked, and they can be used while locked.
- **Start with Windows**: can be turned on in the settings window or from the right-click menu. The program places a shortcut in the current user's Startup folder. Administrator rights are not needed.
- **Custom lyrics cache folder**: choose a folder in the settings window, or restore the default folder. If the chosen folder cannot be used, the default folder is used instead.
- The default lyrics cache is `cache/lyrics/` next to the program: inside the project folder when running from source, and next to `LyricsOverlay.exe` in the packaged version. Lyric files are cleared when the program starts and when it closes. Settings are kept. In a folder you chose, only lyric files written by this program are cleared.
- Drag the window with the left mouse button. Its position is remembered. If the remembered position is off-screen, the default position is used.
- While dragging, the window can snap to a screen edge or a centre line of the screen (on by default), with a short animation. The snap strength can be set from 1 to 32 px, and the default is 8 px.
- If the lyrics do not fit, the overlay grows taller automatically, and it returns to the height you chose once the text fits. If there is not enough room below, it grows upward instead.
- When the mouse moves over the overlay, four small thin-line icons appear: lyrics on/off, lock, settings, and close. By default they are in the top-right corner. They can also be placed in the bottom-right corner, in a vertical line on the right side, or centred at the top.
- When locked, mouse clicks, drags, and right-clicks pass through the overlay, which prevents accidental changes. The lock shortcut can be customised. The default is **Ctrl+Alt+Shift+L**.
- The interface language can be 繁體中文, 简体中文, or English. The default is English.
- Only one overlay can run at a time. If you start it again while it is already running, a message says that the lyrics overlay is already running, and a second overlay is not opened.
- Messages are shown when no music is playing, when lyrics cannot be found, or when a download fails.
- Settings are saved automatically and kept the next time the program starts.

### How to use

#### Buttons on the overlay

The buttons are normally hidden. Move the mouse over the lyrics overlay to show the small white thin-line icons. In the default top-right position, the four icons are, from left to right:

| Icon | Action |
| --- | --- |
| Eye icon | Turns the lyrics display on or off. The program does not quit when the lyrics are hidden, and the lyrics keep syncing in the background. |
| Lock icon | Locks the overlay. |
| Menu icon | Opens the settings window. |
| Cross icon | Quits the whole program. |

The three icons centred at the bottom are previous, play/pause, and next.

After the lyrics are turned off, move the mouse to where the overlay was. A faint background and a hint appear, and the switch turns the lyrics back on. You can also turn them back on from the system tray icon.

#### Locking and unlocking

- To lock: click the lock icon on the overlay, tick "Lock" in the settings window, or choose "Lock" from the system tray menu.
- When locked, clicks go to the window underneath, the lyrics keep updating, and the playback controls can still be used.
- When locked, the unlock icon is normally hidden. Move the mouse over the overlay and towards the unlock icon to show it. Click it to unlock.
- Other ways to unlock: press the lock shortcut, right-click the system tray icon and choose "Unlock", or untick "Lock" in the settings window.
- To customise the shortcut: click the shortcut field in the settings window, then press the key combination you want. The shortcut can also be cleared.

#### Right-click menu

Right-click the overlay, while it is unlocked, or the system tray icon to choose: show lyrics, lock or unlock, settings, move the lyric timing earlier or later by 0.5 seconds, reset the lyric timing, move back to the bottom centre of the screen, Start with Windows, and quit.

#### Settings window

To open it: click the menu icon on the overlay, choose "Settings…" from the right-click menu, or left-click the system tray icon.

You can adjust:

- Show lyrics, lock, and Start with Windows
- Language: 繁體中文, 简体中文, English
- Lyric size (50% to 300%)
- Overlay width and height. When "Overlay size follows lyrics size" is on, the overlay scales together with the lyric size
- Lyric colour, text outline, and outline colour
- Background opacity (0% to 100%) and background colour
- Button position: top right, bottom right, right side vertical, or top centre
- Snapping to screen edges and the centre while dragging, and the snap strength
- A line "album-title-artist" below the lyrics
- Lock shortcut
- Lyric timing, earlier or later by 0.5 seconds
- Lyrics cache location
- Move back to the bottom centre of the screen, restore the default appearance, open the project folder, and open the cache folder

Lyric size, overlay size, background opacity, and snap strength can be changed by dragging the slider, clicking "−", typing a number, or clicking "＋". The height of the settings window can be changed, and it is remembered. Closing the settings window does not close the overlay.

#### System tray icon

- Left-click once: opens the settings window.
- Left-click twice: turns the lyrics display on or off.
- Right-click: shows the menu.

#### Quitting

Click the cross icon on the overlay, or choose "Quit" from the right-click menu.

### Using the packaged version

1. Download `LyricsOverlay-windows.zip` from [Releases](https://github.com/Alurel0ve/apple-music-lyrics-overlay/releases).
2. Extract the zip to a folder you can write to. Do not run it from inside the zip.
3. Open the extracted `LyricsOverlay` folder and double-click `LyricsOverlay.exe`. Python is not required. Keep the `_internal` folder.
4. Before using it, install Ampify and enable `lyrics-bridge`, as described in "Prerequisite: Ampify" above. The extension is in the extracted `LyricsOverlay\ampify-extension\lyrics-bridge` folder.

If Windows shows a SmartScreen prompt, and you have confirmed that the file comes from this project, choose "More info" and then "Run anyway".

### Running from source

- Windows 10 / 11, Python 3.10 or later, and [PySide6](https://pypi.org/project/PySide6/).

```powershell
D:\anaconda\python.exe -m pip install -r requirements.txt
D:\anaconda\python.exe -m lyrics_overlay
```

You can also double-click `run.bat`, or run `main.py` in VS Code.

Before using it, install Ampify and enable `lyrics-bridge`, as described in "Prerequisite: Ampify" above. The extension is in `ampify-extension\lyrics-bridge`.

Playback information is read by the built-in `smtc_reader.exe`. If it cannot run, the PowerShell that comes with Windows is used instead.

### Project structure

```
apple-music-lyrics-overlay/
├─ main.py                    # Entry point for running from VS Code
├─ run.bat                    # Double-click to start, without a console window
├─ lyrics_overlay.ico         # Icon
├─ requirements.txt
├─ README.md
├─ ampify-extension/
│  └─ lyrics-bridge/          # Ampify extension that writes Apple Music lyrics to a file
│     ├─ main.js
│     └─ manifest.json
└─ lyrics_overlay/
   ├─ __main__.py             # Program entry point; prevents opening it twice
   ├─ overlay.py              # Lyrics window, buttons, playback controls, right-click menu, system tray, shortcuts
   ├─ settings_dialog.py      # Settings window
   ├─ i18n.py                 # Interface text
   ├─ media.py                # Reads the Windows now-playing information and sends playback commands
   ├─ smtc_reader.exe         # Native reader
   ├─ smtc_reader.cpp         # Source code of smtc_reader.exe
   ├─ smtc_reader.ps1         # Fallback PowerShell reader
   ├─ ampify_lyrics.py        # Reads lyrics written by the Ampify lyrics-bridge extension
   ├─ apple_lyrics.py         # Reads lyrics that Apple Music has cached locally
   ├─ apple_lyrics_load.py    # Older lyrics-panel loading method, no longer used
   ├─ lyrics.py               # LRCLIB download and cache, and Apple Music's local lyrics
   ├─ lrc.py                  # Parses LRC timed lyrics
   ├─ autostart.py            # Start with Windows
   └─ paths.py                # Chooses the program folder
```

### Known limitations

- It runs only on Windows.
- To reliably get Apple Music's own lyrics, Ampify must be installed and lyrics-bridge must be enabled. Without Ampify, the overlay can only read lyrics that Apple Music has already cached locally, or fall back to LRCLIB.
- Apple Music may also clear the lyric files it has cached locally.
- Ampify loads inside Apple Music and uses Apple Music's unpublished internal interfaces. After an Apple Music or Ampify update, the lyrics bridge may stop working for a while.
- Confirming which song an Apple Music lyric file belongs to requires access to Apple's public lookup service.
- If the lock shortcut is already used by another program, the shortcut will not work. In that case, unlock from the system tray icon, or choose another shortcut.
- How well the lyrics stay in sync depends on the lyric data itself. If it is off, adjust the earlier/later timing.
- The copyright of the lyrics belongs to the original authors.
