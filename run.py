"""Start Training Hub. Double-click the start script for your computer, or run: python run.py"""
import os
import socket
import webbrowser
from threading import Timer

import uvicorn

PORT = int(os.getenv("PORT", "8000"))


def lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("10.255.255.255", 1))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except OSError:
        return "your-computer-ip"


if __name__ == "__main__":
    print("\n  Training Hub is starting.")
    print(f"  On this computer:   http://localhost:{PORT}")
    print(f"  On your phone (same Wi-Fi): http://{lan_ip()}:{PORT}")
    print("  Leave this window open while you use the app. Close it to stop.\n")
    Timer(1.5, lambda: webbrowser.open(f"http://localhost:{PORT}")).start()
    uvicorn.run("app.main:app", host="0.0.0.0", port=PORT)
