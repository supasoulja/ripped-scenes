# Ripped Scenes

A cross-platform DVD ripper with a clean GUI. Rip your DVDs to MP4, MKV, or ISO on macOS and Windows.

Powered by [HandBrakeCLI](https://handbrake.fr/) for encoding and [libdvdcss](https://www.videolan.org/developers/libdvdcss.html) for CSS-encrypted disc support.

---

## Features

- **Auto-detect** inserted DVDs (macOS and Windows)
- **Scan** disc titles, audio tracks, subtitles, and chapters
- **Rip to MP4** (H.264) — most compatible format
- **Rip to MKV** — keeps all audio/subtitle tracks
- **Rip to ISO** — full disc image backup
- **4K presets** alongside 1080p, 720p, and 480p options
- **Real-time progress** bar with ETA
- **Open VIDEO_TS folders** from your file system (no disc needed)
- **Remembers your preferences** between sessions
- **Collapsible log panel** for detailed output

---

## Setup

### macOS

1. **Install Homebrew** (if you don't have it):
   ```bash
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   ```

2. **Install dependencies:**
   ```bash
   brew install handbrake libdvdcss
   ```

3. **Install Python packages:**
   ```bash
   pip install PyQt6
   ```

4. **Run the app:**
   ```bash
   cd ripped-scenes
   python main.py
   ```

5. **Optional — package as a .app bundle:**
   ```bash
   pip install py2app
   python setup.py py2app
   ```
   The app will be in `dist/Ripped Scenes.app`.

### Windows

1. **Install HandBrakeCLI:**
   - Download from https://handbrake.fr/downloads2.php
   - Extract `HandBrakeCLI.exe` and add its folder to your system PATH
   - Or place `HandBrakeCLI.exe` in `C:\Program Files\HandBrake\`

2. **Install libdvdcss** (for encrypted DVDs):
   - Download from https://www.videolan.org/developers/libdvdcss.html
   - Place `libdvdcss-2.dll` in the same folder as HandBrakeCLI, or in `C:\Program Files\VideoLAN\VLC\`

3. **Install Python packages:**
   ```bash
   pip install PyQt6
   ```

4. **Run the app:**
   ```bash
   cd ripped-scenes
   python main.py
   ```

5. **Optional — package as an .exe:**
   ```bash
   pip install pyinstaller
   pyinstaller ripped_scenes.spec
   ```
   The app will be in `dist/Ripped Scenes/`.

---

## How to Use

### Ripping a DVD

1. **Insert a DVD** into your drive. The app will auto-detect it and scan for titles.
2. **Select titles** to rip using the checkboxes. Titles longer than 1 minute are auto-selected (skipping menus).
3. **Choose a format:**
   - **MP4 (H.264)** — plays everywhere (TV, phone, web)
   - **MKV** — best for archiving, keeps all audio and subtitle tracks
   - **ISO (Disc Image)** — exact copy of the disc, no re-encoding
4. **Choose a preset** (for MP4/MKV):
   - 4K presets for upscaling or high-quality encodes
   - 1080p/720p/480p for standard rips
   - "HQ" and "Super HQ" for higher quality at larger file sizes
5. **Set the output folder** using the Browse button.
6. **Click "Start Rip"** and wait for it to finish. The progress bar shows percentage and ETA.
7. **Click "Eject"** when done, or enable auto-eject in the future.

### Ripping from a Folder

If you have a `VIDEO_TS` folder on your hard drive:

1. Go to **File > Open VIDEO_TS Folder...**
2. Select the folder containing `VIDEO_TS` (or the `VIDEO_TS` folder itself)
3. The app will scan and list titles just like a physical disc

### Tips

- **Cancelling:** Click "Cancel" at any time. The partial output file will remain on disk — delete it manually if you don't want it.
- **Logs:** Click "Show Log" at the bottom to see the full HandBrakeCLI output, useful for troubleshooting.
- **Preferences** (output folder, format, preset) are saved automatically and restored on next launch.
- **Multiple titles:** Select several titles at once and they'll be ripped sequentially with individual progress tracking.

---

## Troubleshooting

| Problem | Solution |
|---------|----------|
| "HandBrakeCLI not found" | Make sure HandBrakeCLI is installed and on your PATH |
| "libdvdcss not found" | Install via Homebrew (macOS) or download the DLL (Windows) |
| Disc not detected | Check that the disc is mounted. On macOS, look in `/Volumes/`. On Windows, check your DVD drive letter. |
| Scan times out | Some discs take a while. Try again, or rip from a VIDEO_TS folder copied to your hard drive. |
| Rip fails immediately | Open the log panel and check the HandBrakeCLI output for details. |

---

## Project Structure

```
ripped-scenes/
  main.py              # App entry point
  setup.py             # macOS .app packaging (py2app)
  ripped_scenes.spec   # Windows .exe packaging (PyInstaller)
  requirements.txt     # Python dependencies
  core/
    config.py          # User preferences
    disc.py            # DVD detection & title scanning
    ripper.py          # Encoding engine (MP4/MKV/ISO)
  ui/
    app.py             # Main window
    widgets.py         # Custom GUI widgets
  utils/
    deps.py            # Dependency checker
    process.py         # Subprocess runner with progress parsing
  resources/
    icon.icns          # macOS app icon
    icon.ico           # Windows app icon
```

---

## License

Personal use. Built with HandBrakeCLI (GPL) and PyQt6 (GPL).
