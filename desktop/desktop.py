"""Ami Events Finder desktop app: starts the local server and opens it in its own window.

Run from source:   python desktop/desktop.py
Build the .exe:    desktop\\build_windows.bat   ->  dist\\AmiEventsFinder.exe
"""
import os, pathlib, socket, sys, threading, time, webbrowser

os.environ["AMI_DESKTOP"] = "1"
if not getattr(sys, "frozen", False):
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ.setdefault("AMI_QUIET", "1")

from server import app  # noqa: E402


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def main():
    port = free_port()
    httpd = app.serve("127.0.0.1", port)          # this computer only
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/"
    time.sleep(0.3)
    try:
        import webview
        webview.create_window("Ami Events Finder", url, width=1380, height=900, min_size=(380, 600))
        webview.start(private_mode=False)          # keeps you signed in between launches
    except Exception as e:                         # no pywebview / WebView2: use the normal browser instead
        print("Opening in your browser instead of a window:", e)
        webbrowser.open(url)
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            pass
    httpd.shutdown()


if __name__ == "__main__":
    main()
