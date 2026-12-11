"""
Color Overlay AI — study/practice prototype.

The overlay displays a single square that flashes colors corresponding
to answers (A: red, B: blue, C: green, D: yellow).
"""
import asyncio
import io
import json
import os
import re
import sys
import threading
import urllib.parse
from pathlib import Path

import requests
from PIL import Image
from PySide6.QtCore import Qt, QTimer, Signal, QObject, QEvent, QBuffer, QIODevice
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication, QWidget, QHBoxLayout, QPushButton, QDialog, QFormLayout,
    QSpinBox, QDoubleSpinBox, QCheckBox, QMenu, QLineEdit, QLabel,
    QMessageBox, QVBoxLayout
)

APP_DIR = Path.home() / ".color_overlay_ai"
CONFIG_PATH = APP_DIR / "settings.json"
DEFAULTS = {
    "size": 24, "gap": 4, "opacity": 0.98,
    "x": None, "y": None, "selected": None, "visible": True,
    "always_on_top": True,
    "api_base": "https://generativelanguage.googleapis.com/v1beta",
    "model": "gemini-3.8-flash",
    "api_key": "",
    "tesseract_cmd": "",
    "auto_analyze": True,
    "auto_interval": 5
}
COLORS = ["#ef4444", "#3b82f6", "#22c55e", "#eab308"]  # Red (A), Blue (B), Green (C), Yellow (D)
IDLE_COLOR = "#334155"
SCANNING_COLOR = "#f59e0b"

def extract_screen_text(img, tesseract_cmd=""):
    """Extract text from screenshot using Windows native OCR first, pytesseract fallback."""
    # 1. Native Windows 10/11 WinRT OCR (built-in, zero external installation required)
    try:
        from winrt.windows.media.ocr import OcrEngine
        from winrt.windows.graphics.imaging import BitmapDecoder
        from winrt.windows.storage.streams import InMemoryRandomAccessStream, DataWriter

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        data = buf.getvalue()

        async def _run_winrt():
            stream = InMemoryRandomAccessStream()
            writer = DataWriter(stream)
            writer.write_bytes(data)
            await writer.store_async()
            await writer.flush_async()
            writer.detach_stream()
            stream.seek(0)

            decoder = await BitmapDecoder.create_async(stream)
            bmp = await decoder.get_software_bitmap_async()
            engine = OcrEngine.try_create_from_user_profile_languages()
            if not engine:
                return ""
            res = await engine.recognize_async(bmp)
            return "\n".join(line.text for line in res.lines)

        text = asyncio.run(_run_winrt())
        if text and text.strip():
            return text.strip()
    except Exception:
        pass

    # 2. Pytesseract fallback if Tesseract is installed
    try:
        import pytesseract
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        text = pytesseract.image_to_string(img).strip()
        if text:
            return text
    except Exception:
        pass

    return ""

import tempfile

def get_config_path():
    try:
        d = Path(tempfile.gettempdir()) / "ColorOverlayAI"
        d.mkdir(parents=True, exist_ok=True)
        return d / "settings.json"
    except Exception:
        return Path("settings.json")

def load_settings():
    s = DEFAULTS.copy()
    try:
        p = get_config_path()
        if p.exists() and p.stat().st_size > 0:
            s.update(json.loads(p.read_text(encoding="utf-8")))
    except Exception:
        pass
    s["api_key"] = os.environ.get("GEMINI_API_KEY", os.environ.get("OPENAI_API_KEY", s.get("api_key", "")))
    return s

def save_settings(settings):
    try:
        p = get_config_path()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(settings, indent=2), encoding="utf-8")
    except Exception:
        pass

class Signals(QObject):
    answer = Signal(object, str)
    error = Signal(str)
    status = Signal(str)
    scanning = Signal(bool)

class SettingsDialog(QDialog):
    def __init__(self, overlay):
        super().__init__(overlay)
        self.overlay = overlay
        self.setWindowTitle("Color Overlay AI settings")
        self.setMinimumWidth(440)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        layout.addLayout(form)

        self.size = QSpinBox(); self.size.setRange(4, 48); self.size.setSuffix(" px")
        self.size.setValue(overlay.settings["size"]); form.addRow("Square size", self.size)
        self.opacity = QDoubleSpinBox(); self.opacity.setRange(.2, 1); self.opacity.setSingleStep(.05)
        self.opacity.setDecimals(2); self.opacity.setValue(overlay.settings["opacity"])
        form.addRow("Opacity", self.opacity)
        self.top = QCheckBox("Keep overlay above other windows")
        self.top.setChecked(overlay.settings["always_on_top"]); form.addRow(self.top)

        self.auto_cb = QCheckBox("Automatically analyze screen for MCQs")
        self.auto_cb.setChecked(overlay.settings.get("auto_analyze", True)); form.addRow(self.auto_cb)
        self.interval = QSpinBox(); self.interval.setRange(1, 30); self.interval.setSuffix(" s")
        self.interval.setValue(int(overlay.settings.get("auto_interval", 2))); form.addRow("Auto-analysis interval", self.interval)

        self.base = QLineEdit(overlay.settings["api_base"])
        form.addRow("API base URL (leave default for free AI)", self.base)
        self.model = QLineEdit(overlay.settings["model"])
        form.addRow("Model name", self.model)
        self.key = QLineEdit(overlay.settings.get("api_key", ""))
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText("Optional: Gemini (AIzaSy...), OpenAI (sk-...), or Groq")
        form.addRow("API key (Gemini / OpenAI / Groq)", self.key)

        note = QLabel(
            "Screen analysis detects MCQs and flashes colors automatically:\n"
            "• Red = A   • Blue = B   • Green = C   • Yellow = D\n"
            "Click the square anytime to manually cycle colors."
        )
        note.setWordWrap(True); layout.addWidget(note)
        save_btn = QPushButton("Save settings")
        save_btn.clicked.connect(self.apply); layout.addWidget(save_btn)

    def apply(self):
        s = self.overlay.settings
        s.update({
            "size": self.size.value(),
            "opacity": self.opacity.value(), "always_on_top": self.top.isChecked(),
            "api_base": self.base.text().strip().rstrip("/"),
            "model": self.model.text().strip(),
            "api_key": self.key.text().strip(),
            "auto_analyze": self.auto_cb.isChecked(),
            "auto_interval": self.interval.value()
        })
        save_settings(s)
        self.overlay.apply_window_flags()
        self.overlay.refresh()
        self.overlay.update_auto_timer()
        self.accept()

class Overlay(QWidget):
    def __init__(self):
        super().__init__()
        self.settings = load_settings()
        self.signals = Signals()
        self.signals.answer.connect(self.set_answer)
        self.signals.error.connect(self.show_error)
        self.signals.status.connect(self.set_status)
        self.signals.scanning.connect(self.set_scanning)

        self.drag_offset = None
        self.drag_start = None
        self.is_scanning = False
        self.setWindowTitle("Color Overlay AI")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.apply_window_flags()

        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(2, 2, 2, 2)
        self.button = QPushButton("")
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.button.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.button.installEventFilter(self)
        self.button.clicked.connect(self.on_square_clicked)
        self.row.addWidget(self.button)

        self.flash_timer = QTimer(self)
        self.flash_timer.setInterval(180)
        self.flash_timer.timeout.connect(self._flash_step)
        self.flash_count = 0
        self.flash_target = None

        self.refresh()
        if self.settings.get("x") is not None and self.settings.get("y") is not None:
            self.move(int(self.settings["x"]), int(self.settings["y"]))
        else:
            screen = QApplication.primaryScreen()
            if screen:
                g = screen.availableGeometry()
                self.move(g.center().x() - 12, g.center().y() - 150)

        self.capture_shortcut = QShortcut(QKeySequence("Ctrl+Alt+Q"), self)
        self.capture_shortcut.activated.connect(lambda: self.analyze_screen(auto=False))
        self.toggle_shortcut = QShortcut(QKeySequence("Ctrl+Alt+M"), self)
        self.toggle_shortcut.activated.connect(self.toggle_visibility)
        self.auto_shortcut = QShortcut(QKeySequence("Ctrl+Alt+A"), self)
        self.auto_shortcut.activated.connect(self.toggle_auto_analyze)

        for i in range(4):
            sc = QShortcut(QKeySequence(f"Ctrl+Alt+{i+1}"), self)
            sc.activated.connect(lambda idx=i: self.select_color(idx))
        clear = QShortcut(QKeySequence("Ctrl+Alt+0"), self)
        clear.activated.connect(lambda: self.select_color(None))

        self.last_ocr_text = ""
        self.last_screen_thumb = b""
        self.is_analyzing = False
        self.auto_timer = QTimer(self)
        self.auto_timer.timeout.connect(self._auto_check)
        self.update_auto_timer()

        self.settings["visible"] = True
        self.show()
        self.raise_()
        self.activateWindow()

    def on_square_clicked(self):
        # Click the square to analyze the on-screen question and display the correct answer color
        self.analyze_screen(auto=False)

    def eventFilter(self, obj, event):
        if obj == self.button:
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self.drag_offset = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                self.drag_start = event.globalPosition().toPoint()
                self.has_dragged = False
                return False
            elif event.type() == QEvent.Type.MouseMove and self.drag_offset and event.buttons() & Qt.MouseButton.LeftButton:
                if (event.globalPosition().toPoint() - self.drag_start).manhattanLength() > 4:
                    self.has_dragged = True
                    self.move(event.globalPosition().toPoint() - self.drag_offset)
                    return True
            elif event.type() == QEvent.Type.MouseButtonRelease:
                if self.drag_offset:
                    self.drag_offset = None
                    self.settings["x"], self.settings["y"] = self.x(), self.y()
                    save_settings(self.settings)
                if getattr(self, "has_dragged", False):
                    self.has_dragged = False
                    return True
        return super().eventFilter(obj, event)

    def apply_window_flags(self):
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)

    def _apply_color(self, color):
        size = int(self.settings["size"])
        self.button.setFixedSize(size, size)
        if self.is_scanning:
            border = "2px solid #f59e0b"
        elif color != IDLE_COLOR:
            border = "2px solid white"
        else:
            border = "2px solid #38bdf8"
        self.button.setStyleSheet(
            f"background-color:{color}; border:{border}; border-radius:3px;"
        )

    def refresh(self):
        sel = self.settings.get("selected")
        c = COLORS[sel] if (sel is not None and 0 <= sel < len(COLORS)) else IDLE_COLOR
        self._apply_color(c)
        self.setWindowOpacity(float(self.settings["opacity"]))
        self.adjustSize()
        save_settings(self.settings)

    def set_scanning(self, scanning):
        self.is_scanning = scanning
        self.refresh()

    def flash_color(self, color):
        self.flash_target = color
        self.flash_count = 6  # 3 flash pulses
        self.flash_timer.start(180)
        self._flash_step()

    def _flash_step(self):
        if self.flash_count <= 0:
            self.flash_timer.stop()
            self._apply_color(self.flash_target)
            return
        c = self.flash_target if (self.flash_count % 2 == 0) else IDLE_COLOR
        self._apply_color(c)
        self.flash_count -= 1

    def select_color(self, idx):
        self.flash_timer.stop()
        self.settings["selected"] = idx
        self.refresh()
        if idx is not None:
            self.flash_color(COLORS[idx])

    def cycle_color(self):
        cur = self.settings.get("selected")
        nxt = 0 if cur is None else ((cur + 1) % len(COLORS))
        self.select_color(nxt)

    def set_answer(self, idx, status):
        self.set_status(status)
        self.select_color(idx)

    def set_status(self, status):
        self.setToolTip(status)

    def show_error(self, message):
        QMessageBox.warning(self, "Color Overlay AI", message)

    def toggle_visibility(self):
        if self.isVisible():
            self.hide()
            self.settings["visible"] = False
        else:
            self.settings["visible"] = True
            self.show()
        save_settings(self.settings)

    def open_settings(self):
        if SettingsDialog(self).exec():
            self.refresh()

    def update_auto_timer(self):
        if self.settings.get("auto_analyze", True):
            interval_ms = int(self.settings.get("auto_interval", 2)) * 1000
            self.auto_timer.start(interval_ms)
        else:
            self.auto_timer.stop()

    def toggle_auto_analyze(self):
        cur = self.settings.get("auto_analyze", True)
        self.settings["auto_analyze"] = not cur
        save_settings(self.settings)
        self.update_auto_timer()
        st = "enabled" if self.settings["auto_analyze"] else "disabled"
        self.set_status(f"Auto-analysis {st}")

    def _auto_check(self):
        if self.settings.get("auto_analyze", True) and not self.is_analyzing:
            self.analyze_screen(auto=True)

    def analyze_screen(self, auto=False):
        if self.is_analyzing:
            return
        self.is_analyzing = True
        try:
            screen = QApplication.primaryScreen()
            if not screen:
                self.is_analyzing = False
                return
            pix = screen.grabWindow(0)
            buf = QBuffer()
            buf.open(QIODevice.OpenModeFlag.ReadWrite)
            pix.save(buf, "PNG")
            img = Image.open(io.BytesIO(buf.data().data()))
        except Exception as e:
            self.is_analyzing = False
            if not auto:
                self.signals.error.emit(f"Screen capture failed: {e}")
            return
        threading.Thread(target=self._analyze_worker, args=(img, auto), daemon=True).start()

    def _analyze_worker(self, img, auto=False):
        try:
            self.signals.scanning.emit(True)

            # Fast perceptual screen differential check to prevent wasting quota
            thumb = img.convert("L").resize((64, 36), Image.Resampling.BILINEAR).tobytes()
            if auto and self.last_screen_thumb == thumb:
                return
            self.last_screen_thumb = thumb

            text = extract_screen_text(img, self.settings.get("tesseract_cmd", ""))
            if not text or len(text.strip()) < 10:
                if not auto:
                    self.signals.error.emit("OCR found no readable text on screen.")
                return

            sample = text[:4000]
            if auto and sample == self.last_ocr_text:
                return
            self.last_ocr_text = sample

            prompt = (
                "Identify the multiple-choice question from the text below and solve it. "
                "Calculate the correct answer and find the matching option: A, B, C, or D. "
                "(If options are listed in order, 1st option is A, 2nd is B, 3rd is C, 4th is D). "
                "Respond with ONLY the single capital letter: A, B, C, or D. "
                "Do NOT write any calculations or other words.\n\n"
                f"QUESTION TEXT:\n{text[:8000]}"
            )

            base = self.settings.get("api_base", "").strip().rstrip("/")
            key = self.settings.get("api_key", "").strip()
            model = self.settings.get("model", "gemini-3.1-flash-lite").strip()

            result = ""
            last_err = ""
            # 1. Native Google Gemini API key (AQ... or AIzaSy... or googleapis.com)
            if key.startswith("AQ.") or key.startswith("AIza") or "googleapis.com" in base or "gemini" in model.lower():
                candidate_models = ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-flash-latest", "gemini-flash-lite-latest", "gemini-3.8-flash"]
                if model and model not in candidate_models and "openai" not in model.lower():
                    candidate_models.insert(0, model)

                for try_model in candidate_models:
                    try:
                        gemini_url = f"https://generativelanguage.googleapis.com/v1beta/models/{try_model}:generateContent?key={key}"
                        resp = requests.post(
                            gemini_url,
                            json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0, "maxOutputTokens": 10}},
                            timeout=10
                        )
                        if resp.status_code == 200:
                            data = resp.json()
                            if "candidates" in data and len(data["candidates"]) > 0:
                                result = data["candidates"][0]["content"]["parts"][0]["text"].strip().upper()
                                if result:
                                    break
                        elif resp.status_code == 429:
                            last_err = f"Gemini quota limit reached ({try_model} 429)."
                            continue
                        elif resp.status_code == 503:
                            last_err = f"Gemini server temporarily overloaded ({try_model} 503)."
                            continue
                    except Exception as e:
                        last_err = str(e)
                        continue

            # 2. Groq API key (gsk_...)
            elif key.startswith("gsk_") or "groq.com" in base:
                groq_url = "https://api.groq.com/openai/v1/chat/completions"
                groq_model = "llama-3.3-70b-versatile" if not model or "openai" in model.lower() else model
                headers = {"Content-Type": "application/json", "Authorization": f"Bearer {key}"}
                resp = requests.post(
                    groq_url,
                    headers=headers,
                    json={"model": groq_model, "messages": [{"role": "user", "content": prompt}], "temperature": 0},
                    timeout=15
                )
                if resp.status_code == 200:
                    data = resp.json()
                    if "choices" in data and len(data["choices"]) > 0:
                        result = data["choices"][0]["message"]["content"].strip().upper()
                else:
                    last_err = f"Groq returned error {resp.status_code}"

            # 3. Custom OpenAI-compatible endpoint
            elif key or (base and "pollinations" not in base and "openai.com" not in base):
                url = base if base.endswith("/chat/completions") else base + "/chat/completions"
                headers = {"Content-Type": "application/json"}
                if key:
                    headers["Authorization"] = f"Bearer {key}"
                resp = requests.post(
                    url,
                    headers=headers,
                    json={"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0},
                    timeout=15
                )
                if resp.status_code == 200:
                    data = resp.json()
                    if "choices" in data and len(data["choices"]) > 0:
                        result = data["choices"][0]["message"]["content"].strip().upper()
                else:
                    last_err = f"API endpoint returned error {resp.status_code}"

            # Extract option letter A, B, C, or D using regex
            letters = re.findall(r'\b([A-D])\b', result) or re.findall(r'([A-D])', result)
            if letters and "UNCERTAIN" not in result:
                letter = letters[-1]
                idx = {"A": 0, "B": 1, "C": 2, "D": 3}[letter]
                color_names = ["Red", "Blue", "Green", "Yellow"]
                self.signals.answer.emit(idx, f"Option {letter} ({color_names[idx]})")
            else:
                if last_err:
                    self.signals.status.emit(last_err)
                    if not auto:
                        self.signals.error.emit(f"AI Analysis could not complete:\n{last_err}\n\nTip: You can get a free Groq API key (14,400 requests/day) at console.groq.com and paste it in Settings.")
                else:
                    if not auto:
                        self.signals.status.emit("Uncertain: no option detected")
        except Exception as exc:
            msg = str(exc)
            self.signals.status.emit(f"Error: {msg}")
            if not auto:
                self.signals.error.emit(f"Analysis failed: {msg}")
        finally:
            self.signals.scanning.emit(False)
            self.is_analyzing = False

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        auto_action = QAction("Auto-analyze (Ctrl+Alt+A)", self, checkable=True)
        auto_action.setChecked(self.settings.get("auto_analyze", True))
        auto_action.triggered.connect(self.toggle_auto_analyze)
        menu.addAction(auto_action)

        analyze_action = QAction("Analyze now (Ctrl+Alt+Q)", self)
        analyze_action.triggered.connect(lambda: self.analyze_screen(auto=False))
        menu.addAction(analyze_action)

        clear_action = QAction("Clear selection (Ctrl+Alt+0)", self)
        clear_action.triggered.connect(lambda: self.select_color(None))
        menu.addAction(clear_action)

        # Test flash sub-menu
        test_menu = menu.addMenu("Test color flash")
        test_menu.addAction("Option A (Red)", lambda: self.select_color(0))
        test_menu.addAction("Option B (Blue)", lambda: self.select_color(1))
        test_menu.addAction("Option C (Green)", lambda: self.select_color(2))
        test_menu.addAction("Option D (Yellow)", lambda: self.select_color(3))

        toggle_action = QAction("Hide / show (Ctrl+Alt+M)", self)
        toggle_action.triggered.connect(self.toggle_visibility)
        menu.addAction(toggle_action)

        menu.addSeparator()
        settings_action = QAction("Settings…", self)
        settings_action.triggered.connect(self.open_settings)
        menu.addAction(settings_action)

        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(QApplication.instance().quit)
        menu.addAction(quit_action)
        menu.exec(event.globalPos())

    def closeEvent(self, event):
        self.settings["visible"] = False
        save_settings(self.settings)
        event.accept()

def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Color Overlay AI")
    app.setQuitOnLastWindowClosed(False)
    w = Overlay()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
