# -*- coding: utf-8 -*-
"""
studio_app/desktop_app.py
Native Windows Desktop Application Launcher for Studio AI Video Creator.
Uses pywebview with Microsoft Edge WebView2 runtime.
"""

import os
import sys

# Force UTF-8 environment and reconfigure standard streams to prevent charmap errors
os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"

if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

if sys.stderr is not None:
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import time
import socket
import threading
import subprocess
import traceback

def _find_base_dir():
    if "STUDIO_BASE_DIR" in os.environ and os.path.isdir(os.environ["STUDIO_BASE_DIR"]):
        return os.path.abspath(os.environ["STUDIO_BASE_DIR"])
    start = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(__file__)
    cur = os.path.abspath(start)
    for _ in range(6):
        if os.path.exists(os.path.join(cur, "universal_studio")) and os.path.exists(os.path.join(cur, "projects")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

_BASE_DIR = _find_base_dir()
os.environ["STUDIO_BASE_DIR"] = _BASE_DIR

if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

import webview
import uvicorn

MUSE_PORT = 18610
STUDIO_PORT = 18620

def is_port_in_use(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        return s.connect_ex(('127.0.0.1', port)) == 0

def start_muse2api_if_needed():
    if not is_port_in_use(MUSE_PORT):
        print(f"[*] Starting Muse2API Gateway on port {MUSE_PORT}...")
        muse_dir = os.path.join(_BASE_DIR, "tools", "muse2api")
        py_exec = sys.executable if not getattr(sys, 'frozen', False) else "python"
        try:
            subprocess.Popen(
                [py_exec, "-X", "utf8", "-m", "uvicorn", "app:app", "--host", "127.0.0.1", "--port", str(MUSE_PORT)],
                cwd=muse_dir,
                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
            )
            for _ in range(50):
                if is_port_in_use(MUSE_PORT):
                    break
                time.sleep(0.2)
        except Exception as e:
            print(f"[!] Warning: Could not auto-start Muse2API: {e}")

def start_studio_backend_server():
    try:
        from studio_app.studio_backend import app
        config = uvicorn.Config(app=app, host="127.0.0.1", port=STUDIO_PORT, log_level="warning")
        server = uvicorn.Server(config)
        server.run()
    except Exception as e:
        err_path = os.path.join(_BASE_DIR, "backend_error.log")
        with open(err_path, "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        print(f"[!] Error in backend server thread: {e}")

def main():
    try:
        print("=" * 70)
        print("[*] LAUNCHING STUDIO AI VIDEO CREATOR - WINDOWS DESKTOP APP")
        print("=" * 70)

        # 1. Ensure Muse2API is active
        start_muse2api_if_needed()

        # 2. Start Studio Backend API in background thread if not already running
        if not is_port_in_use(STUDIO_PORT):
            backend_thread = threading.Thread(target=start_studio_backend_server, daemon=True)
            backend_thread.start()

            # Wait actively for port STUDIO_PORT to be ready (up to 15s)
            ready = False
            for _ in range(75):
                if is_port_in_use(STUDIO_PORT):
                    ready = True
                    break
                time.sleep(0.2)

            if not ready:
                err_path = os.path.join(_BASE_DIR, "backend_error.log")
                err_details = ""
                if os.path.exists(err_path):
                    with open(err_path, "r", encoding="utf-8") as f:
                        err_details = "\n" + f.read()
                raise RuntimeError(f"Studio Backend Server failed to start on port {STUDIO_PORT}.{err_details}")

        # 3. Create native Windows desktop window using pywebview
        url = f"http://127.0.0.1:{STUDIO_PORT}"
        print(f"[*] Desktop GUI loading from: {url}")

        window = webview.create_window(
            title="Studio AI Video Creator - Windows Desktop Edition",
            url=url,
            width=1380,
            height=850,
            min_size=(1024, 700),
            confirm_close=False,
            text_select=True,
        )

        webview.start(debug=False)
        print("[*] Application closed. Exiting.")
        sys.exit(0)
    except Exception as e:
        crash_log = os.path.join(_BASE_DIR, "desktop_crash.log")
        with open(crash_log, "w", encoding="utf-8") as f:
            f.write(traceback.format_exc())
        print(f"[!] Error: {e}")
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, f"Error starting Studio Desktop App:\n{e}\n\nSee desktop_crash.log for details.", "Studio AI Video Creator", 0x10)
        except Exception:
            pass
        sys.exit(1)

if __name__ == "__main__":
    main()
