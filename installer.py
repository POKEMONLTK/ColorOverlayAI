"""
Color Overlay AI — Windows Installer
"""
import sys
import os
import shutil
import subprocess
import time
from pathlib import Path
from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QLabel, QLineEdit,
    QPushButton, QCheckBox, QProgressBar, QHBoxLayout,
    QFileDialog, QMessageBox
)

def get_payload_path():
    if hasattr(sys, "_MEIPASS"):
        p = Path(sys._MEIPASS) / "ColorOverlayAI.exe"
        if p.exists():
            return p
    local_dist = Path(__file__).resolve().parent / "dist" / "ColorOverlayAI.exe"
    if local_dist.exists():
        return local_dist
    return Path(__file__).resolve().parent / "ColorOverlayAI.exe"

class InstallWorker(QThread):
    progress = Signal(int, str)
    finished_signal = Signal(bool, str)

    def __init__(self, target_dir, create_desktop, create_start, launch):
        super().__init__()
        self.target_dir = Path(target_dir)
        self.create_desktop = create_desktop
        self.create_start = create_start
        self.launch = launch

    def run(self):
        try:
            self.progress.emit(10, "Locating application binary...")
            src = get_payload_path()
            if not src.exists():
                raise FileNotFoundError(f"Source executable not found: {src}")

            self.progress.emit(25, f"Creating destination directory: {self.target_dir}")
            self.target_dir.mkdir(parents=True, exist_ok=True)
            dst_exe = self.target_dir / "ColorOverlayAI.exe"

            self.progress.emit(40, "Closing existing instance and copying ColorOverlayAI.exe...")
            # Terminate any running ColorOverlayAI processes so file is not locked
            try:
                subprocess.run(["taskkill", "/f", "/im", "ColorOverlayAI.exe"], capture_output=True, check=False)
                time.sleep(0.6)
            except Exception:
                pass

            # Copy with retries and lock release
            copied = False
            for attempt in range(5):
                try:
                    if dst_exe.exists():
                        try:
                            dst_exe.unlink()
                        except Exception:
                            pass
                    shutil.copy2(src, dst_exe)
                    copied = True
                    break
                except Exception:
                    time.sleep(0.5)
            if not copied:
                shutil.copy2(src, dst_exe)

            self.progress.emit(65, "Writing uninstaller script...")
            uninst_script = self.target_dir / "uninstall.bat"
            uninst_content = (
                "@echo off\r\n"
                "taskkill /f /im ColorOverlayAI.exe >nul 2>&1\r\n"
                "timeout /t 1 /nobreak >nul\r\n"
                f'del "%USERPROFILE%\\Desktop\\Color Overlay AI.lnk" >nul 2>&1\r\n'
                f'del "%APPDATA%\\Microsoft\\Windows\\Start Menu\\Programs\\Color Overlay AI.lnk" >nul 2>&1\r\n'
                'reg delete "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\ColorOverlayAI" /f >nul 2>&1\r\n'
                'echo Color Overlay AI has been uninstalled.\r\n'
                'pause\r\n'
                'rd /s /q "%~dp0"\r\n'
            )
            uninst_script.write_text(uninst_content, encoding="utf-8")

            # Create shortcuts
            self.progress.emit(80, "Configuring shortcuts...")
            if self.create_desktop:
                desktop_lnk = Path.home() / "Desktop" / "Color Overlay AI.lnk"
                self._create_shortcut(str(dst_exe), str(desktop_lnk))

            if self.create_start:
                start_dir = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
                start_lnk = start_dir / "Color Overlay AI.lnk"
                self._create_shortcut(str(dst_exe), str(start_lnk))

            # Register in Windows Add/Remove Programs (HKCU)
            self._register_uninstall(str(dst_exe), str(uninst_script))

            self.progress.emit(100, "Installation complete!")

            if self.launch:
                subprocess.Popen([str(dst_exe)], creationflags=subprocess.DETACHED_PROCESS if sys.platform == "win32" else 0)

            self.finished_signal.emit(True, "Installation succeeded!")
        except Exception as exc:
            self.finished_signal.emit(False, str(exc))

    def _create_shortcut(self, target, shortcut_path):
        ps_cmd = (
            f'$ws = New-Object -ComObject WScript.Shell; '
            f'$s = $ws.CreateShortcut("{shortcut_path}"); '
            f'$s.TargetPath = "{target}"; '
            f'$s.WorkingDirectory = "{Path(target).parent}"; '
            f'$s.Description = "Color Overlay AI"; '
            f'$s.Save()'
        )
        subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], check=False)

    def _register_uninstall(self, exe_path, uninst_bat):
        try:
            reg_key = r"HKCU\Software\Microsoft\Windows\CurrentVersion\Uninstall\ColorOverlayAI"
            cmds = [
                f'reg add "{reg_key}" /v "DisplayName" /t REG_SZ /d "Color Overlay AI" /f',
                f'reg add "{reg_key}" /v "DisplayIcon" /t REG_SZ /d "{exe_path}" /f',
                f'reg add "{reg_key}" /v "UninstallString" /t REG_SZ /d "\"{uninst_bat}\"" /f',
                f'reg add "{reg_key}" /v "InstallLocation" /t REG_SZ /d "{Path(exe_path).parent}" /f',
                f'reg add "{reg_key}" /v "Publisher" /t REG_SZ /d "Color Overlay AI" /f',
                f'reg add "{reg_key}" /v "DisplayVersion" /t REG_SZ /d "1.0.0" /f'
            ]
            for cmd in cmds:
                subprocess.run(cmd, shell=True, check=False)
        except Exception:
            pass

class InstallerWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Color Overlay AI — Setup")
        self.setFixedSize(520, 360)
        self.setStyleSheet("""
            QWidget {
                background-color: #1e293b;
                color: #f1f5f9;
                font-family: 'Segoe UI', Tahoma, sans-serif;
                font-size: 13px;
            }
            QLabel#Title {
                font-size: 18px;
                font-weight: bold;
                color: #38bdf8;
            }
            QLabel#Sub {
                color: #94a3b8;
                font-size: 12px;
            }
            QLineEdit {
                background-color: #0f172a;
                border: 1px solid #334155;
                border-radius: 4px;
                padding: 6px 10px;
                color: #f8fafc;
            }
            QPushButton {
                background-color: #2563eb;
                color: white;
                border: none;
                border-radius: 4px;
                padding: 8px 18px;
                font-weight: 600;
            }
            QPushButton:hover {
                background-color: #1d4ed8;
            }
            QPushButton:disabled {
                background-color: #475569;
                color: #94a3b8;
            }
            QPushButton#Browse {
                background-color: #334155;
                padding: 6px 12px;
            }
            QPushButton#Browse:hover {
                background-color: #475569;
            }
            QCheckBox {
                spacing: 8px;
            }
            QProgressBar {
                background-color: #0f172a;
                border: 1px solid #334155;
                border-radius: 4px;
                height: 18px;
                text-align: center;
                color: #ffffff;
            }
            QProgressBar::chunk {
                background-color: #0284c7;
                border-radius: 3px;
            }
        """)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)

        title = QLabel("Color Overlay AI Setup")
        title.setObjectName("Title")
        layout.addWidget(title)

        sub = QLabel("Installs the single-square flashing overlay on your PC.")
        sub.setObjectName("Sub")
        layout.addWidget(sub)

        layout.addSpacing(6)

        dest_lbl = QLabel("Installation Folder:")
        layout.addWidget(dest_lbl)

        path_row = QHBoxLayout()
        default_dir = Path.home() / "AppData" / "Local" / "Programs" / "ColorOverlayAI"
        self.path_input = QLineEdit(str(default_dir))
        path_row.addWidget(self.path_input)

        browse_btn = QPushButton("Browse…")
        browse_btn.setObjectName("Browse")
        browse_btn.clicked.connect(self.choose_dir)
        path_row.addWidget(browse_btn)
        layout.addLayout(path_row)

        self.cb_desktop = QCheckBox("Create Desktop Shortcut")
        self.cb_desktop.setChecked(True)
        layout.addWidget(self.cb_desktop)

        self.cb_start = QCheckBox("Create Start Menu Shortcut")
        self.cb_start.setChecked(True)
        layout.addWidget(self.cb_start)

        self.cb_launch = QCheckBox("Launch Color Overlay AI after installation")
        self.cb_launch.setChecked(True)
        layout.addWidget(self.cb_launch)

        self.progress_bar = QProgressBar()
        self.progress_bar.setValue(0)
        self.progress_bar.setVisible(False)
        layout.addWidget(self.progress_bar)

        self.status_lbl = QLabel("")
        self.status_lbl.setObjectName("Sub")
        layout.addWidget(self.status_lbl)

        btn_row = QHBoxLayout()
        btn_row.addStretch()

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("Browse")
        self.cancel_btn.clicked.connect(self.close)
        btn_row.addWidget(self.cancel_btn)

        self.install_btn = QPushButton("Install")
        self.install_btn.clicked.connect(self.start_install)
        btn_row.addWidget(self.install_btn)
        layout.addLayout(btn_row)

    def choose_dir(self):
        d = QFileDialog.getExistingDirectory(self, "Choose installation folder", self.path_input.text())
        if d:
            self.path_input.setText(str(Path(d) / "ColorOverlayAI"))

    def start_install(self):
        dest = self.path_input.text().strip()
        if not dest:
            QMessageBox.warning(self, "Error", "Please select a destination folder.")
            return

        self.install_btn.setEnabled(False)
        self.cancel_btn.setEnabled(False)
        self.path_input.setEnabled(False)
        self.cb_desktop.setEnabled(False)
        self.cb_start.setEnabled(False)
        self.cb_launch.setEnabled(False)
        self.progress_bar.setVisible(True)

        self.worker = InstallWorker(
            dest,
            self.cb_desktop.isChecked(),
            self.cb_start.isChecked(),
            self.cb_launch.isChecked()
        )
        self.worker.progress.connect(self.on_progress)
        self.worker.finished_signal.connect(self.on_finished)
        self.worker.start()

    def on_progress(self, val, msg):
        self.progress_bar.setValue(val)
        self.status_lbl.setText(msg)

    def on_finished(self, success, msg):
        if success:
            self.status_lbl.setText("Installation completed successfully!")
            self.install_btn.setText("Finish")
            self.install_btn.setEnabled(True)
            self.install_btn.clicked.disconnect()
            self.install_btn.clicked.connect(self.close)
        else:
            QMessageBox.critical(self, "Installation Failed", f"Error: {msg}")
            self.install_btn.setEnabled(True)
            self.cancel_btn.setEnabled(True)

def main():
    app = QApplication(sys.argv)
    win = InstallerWindow()
    win.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
