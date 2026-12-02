#!/usr/bin/env python3
"""
Anas Infra Monitor — desktop / server launcher.

Packaged with PyInstaller into a single Windows .exe and Linux binary. When run
it:
  * opens a console and prints a hello banner,
  * pops a small "hello" window with the clickable web-UI link,
  * serves the web UI on the LOCAL NETWORK (0.0.0.0) and prints that link,
  * keeps a persistent SQLite database on disk next to the executable.

Security note: binding to 0.0.0.0 makes the UI reachable by other machines on
your LAN (that is the whole point of the "local network link"). Run it only on
a network you trust; it still runs real terraform/AWS the same way the dev
server does.
"""
import os
import socket
import threading
import webbrowser

PORT = int(os.environ.get("PORT", "8800"))


def lan_ip() -> str:
    """Best-effort primary LAN IPv4 of this machine."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def hello_window(url: str) -> bool:
    """Show a tiny Tk 'hello' window. Returns True if a GUI was shown (and has
    now been closed), False if no display is available."""
    try:
        import tkinter as tk
    except Exception as e:  # headless server, no Tk
        print(f"(no GUI available: {e})", flush=True)
        return False
    try:
        root = tk.Tk()
        root.title("Anas Infra Monitor")
        root.geometry("460x220")
        root.configure(bg="#0d1518")
        tk.Label(root, text="👋  Hello — Anas Infra Monitor is running",
                 font=("Segoe UI", 13, "bold"), fg="#e7f0ef", bg="#0d1518").pack(pady=(24, 6))
        tk.Label(root, text="Open the web UI on your local network:",
                 font=("Segoe UI", 10), fg="#8aa0a2", bg="#0d1518").pack()
        link = tk.Label(root, text=url, fg="#2dd4a7", cursor="hand2", bg="#0d1518",
                        font=("Segoe UI", 12, "underline"))
        link.pack(pady=8)
        link.bind("<Button-1>", lambda e: webbrowser.open(url))
        tk.Label(root, text="Leave this open. Closing it stops the server.",
                 font=("Segoe UI", 9), fg="#5b6b70", bg="#0d1518").pack(pady=14)
        root.mainloop()
        return True
    except Exception as e:
        print(f"(GUI failed to start: {e})", flush=True)
        return False


def main() -> None:
    ip = lan_ip()
    url = f"http://{ip}:{PORT}"
    local = f"http://127.0.0.1:{PORT}"
    print(
        "\n"
        "==========================================================\n"
        "   Anas Infra Monitor\n"
        "==========================================================\n"
        f"  Web UI (this machine):    {local}\n"
        f"  Web UI (local network):   {url}\n"
        "  Persistent DB:            anas_infra.db (next to this program)\n"
        "----------------------------------------------------------\n"
        "  Leave this window open. Close it to stop the server.\n"
        "==========================================================\n",
        flush=True,
    )

    import uvicorn
    from server import app  # bundled alongside this launcher

    config = uvicorn.Config(app, host="0.0.0.0", port=PORT, log_level="info")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()

    try:
        webbrowser.open(local)
    except Exception:
        pass

    if hello_window(url):
        server.should_exit = True           # window closed -> stop serving
    else:
        print("Serving until Ctrl+C.", flush=True)
        try:
            t.join()
        except KeyboardInterrupt:
            server.should_exit = True


if __name__ == "__main__":
    main()
