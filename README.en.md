# Apple Music Lyrics Overlay (apple-music-lyrics-overlay)

A small Windows tool that keeps synced lyrics on screen while **Apple Music** is playing, even after you switch to another window.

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
- Lyric files are stored in the `cache/lyrics/` folder inside the project and are **not uploaded to Git**. These lyric files are cleared when the program starts and when it closes. Settings are kept. The cache stays inside the project.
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

### Method 1: double-click the shortcut "Lyrics Overlay"

Double-click `Lyrics Overlay.lnk` in the project folder to start the overlay, without opening a black command window. Like `run.bat`, it starts pythonw from the project folder.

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
├─ README.md                  # Traditional Chinese documentation
├─ README.en.md               # English documentation
├─ lyrics_overlay/
│  ├─ __main__.py             # Program entry point; prevents opening it twice
│  ├─ overlay.py              # Lyrics window, drawing, hidden buttons, right-click menu, system tray, shortcuts
│  ├─ settings_dialog.py      # Settings window
│  ├─ i18n.py                 # Interface text: Traditional Chinese, Simplified Chinese, English
│  ├─ media.py                # Reads the Windows now-playing information
│  ├─ smtc_reader.exe         # Native reader: reads SMTC and outputs JSON
│  ├─ smtc_reader.cpp         # Source code of smtc_reader.exe
│  ├─ smtc_reader.ps1         # Fallback background PowerShell: reads SMTC and outputs JSON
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
