import os
import socket
import threading
import time
import webbrowser
from pathlib import Path
from urllib.request import ProxyHandler, build_opener
import uvicorn


def run():
    home = Path(os.environ["LOCALAPPDATA"]) / "DocPulseAI"
    home.mkdir(exist_ok=True)
    os.environ["DOCPULSE_HOME"] = str(home)
    os.environ.setdefault("DOCPULSE_OCR", "1")
    os.chdir(home)
    import ctypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p)
    mutex = k32.CreateMutexW(None, False, r"Local\DocPulseAI")
    error = ctypes.get_last_error()
    if not mutex:
        raise ctypes.WinError(error)
    port_file = home / "port.txt"
    if error == 183:
        open_ready(port_file)
        return
    port_file.unlink(missing_ok=True)
    from app.main import app
    with socket.socket() as sock:
        try:
            sock.bind(("127.0.0.1", 18765))
        except OSError:
            sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        port_file.write_text(str(port))
        threading.Thread(target=open_ready, args=(port_file,), daemon=True).start()
        print(f"DocPulse AI - http://127.0.0.1:{port} - Ctrl+C to stop")
        uvicorn.Server(uvicorn.Config(app, loop="asyncio", http="h11", ws="none")).run(sockets=[sock])


def open_ready(port_file):
    direct = build_opener(ProxyHandler({}))
    for _ in range(100):
        try:
            port = int(port_file.read_text())
            if not 1 <= port <= 65535:
                raise ValueError
            url = f"http://127.0.0.1:{port}"
            with direct.open(url + "/api/health", timeout=1) as response:
                if b"template_count" in response.read():
                    webbrowser.open(url)
                    return
        except (OSError, ValueError):
            pass
        time.sleep(.2)
    print("Cannot connect. Check the first DocPulse AI window.")


if __name__ == "__main__":
    try:
        run()
    except Exception:
        import traceback
        traceback.print_exc()
        input("Startup failed. Press Enter to close.")
