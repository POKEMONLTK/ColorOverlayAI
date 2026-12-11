# Color Overlay AI

Floating single-square desktop overlay that captures the screen, extracts MCQ text via Windows OCR, and flashes the answer color.

| Option | Color |
| :--- | :--- |
| **A** | Red |
| **B** | Blue |
| **C** | Green |
| **D** | Yellow |

Border states: cyan = idle, amber = scanning, white = answer selected.

## Quick Start (Download & Run)

Requires **Windows 10/11** and **Python 3.10+**.

1. Click **Code -> Download ZIP** (and extract) or clone the repo:
   ```bash
   git clone <your-repo-url>
   cd ColorOverlayAI
   ```
2. Double-click **`run.bat`** (first run installs dependencies into `.venv` automatically).

Or run manually:
```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## Usage & Controls

- **Left-click square**: Analyze current screen and show the answer color.
- **Drag square**: Reposition anywhere on screen.
- **Right-click square**: Open **Settings**, test colors, or **Quit**.
- **Shortcuts**:
  - `Ctrl+Alt+Q` — Analyze screen now
  - `Ctrl+Alt+A` — Toggle auto-analysis
  - `Ctrl+Alt+M` — Hide / show overlay
  - `Ctrl+Alt+0` — Reset to idle
  - `Ctrl+Alt+1..4` — Manually show A/B/C/D color

## API Key Setup

Right-click the square -> **Settings…** and paste a key (or set `GEMINI_API_KEY` / `OPENAI_API_KEY`):
- **Gemini** (`AIza...` or `AQ....`)
- **Groq** (`gsk_...`)
- Any OpenAI-compatible base URL & model

## Optional: Build Standalone `.exe` & Installer

```bash
pip install pyinstaller
pyinstaller --clean --noconfirm --onefile --windowed --hidden-import winrt.windows.media.ocr --hidden-import winrt.windows.graphics.imaging --hidden-import winrt.windows.storage.streams --name ColorOverlayAI main.py
pyinstaller --clean --noconfirm --onefile --windowed --name ColorOverlayAI_Setup --add-data "dist/ColorOverlayAI.exe;." installer.py
```
