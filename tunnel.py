"""
tunnel.py - downloads cloudflared.exe if not present, starts a Cloudflare
quick tunnel (no account needed) to the dashboard port, and reads the public
URL from its output. Same interface as the bore version:
start_tunnel(local_port) -> (process, url).
"""
import os
import re
import subprocess
import threading
import urllib.request

CLOUDFLARED_URL = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
CLOUDFLARED_EXE = "cloudflared.exe"

# (?!api\.) skips the api.trycloudflare.com address that appears in error messages
URL_PATTERN = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")


def ensure_binary():
    if os.path.exists(CLOUDFLARED_EXE) and os.path.getsize(CLOUDFLARED_EXE) > 1_000_000:
        print("[tunnel] cloudflared.exe already present, skipping download.")
        return CLOUDFLARED_EXE

    print("[tunnel] Downloading cloudflared.exe...")
    urllib.request.urlretrieve(CLOUDFLARED_URL, CLOUDFLARED_EXE)

    if not os.path.exists(CLOUDFLARED_EXE) or os.path.getsize(CLOUDFLARED_EXE) < 1_000_000:
        raise RuntimeError("cloudflared.exe download looks incomplete.")

    print("[tunnel] cloudflared.exe ready.")
    return CLOUDFLARED_EXE


def start_tunnel(local_port, timeout_seconds=40):
    exe = ensure_binary()

    process = subprocess.Popen(
        [exe, "tunnel", "--url", f"http://localhost:{local_port}", "--no-autoupdate"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        bufsize=1,
    )

    found = {"value": None}
    found_event = threading.Event()

    def drain_output():
        for line in process.stdout:
            print(f"[cloudflared] {line.rstrip()}")
            if found["value"] is None:
                match = URL_PATTERN.search(line)
                if match:
                    found["value"] = match.group(0)
                    found_event.set()

    threading.Thread(target=drain_output, daemon=True).start()

    if not found_event.wait(timeout=timeout_seconds):
        process.kill()
        raise RuntimeError(
            f"Could not detect the tunnel URL within {timeout_seconds}s. "
            "Check the [cloudflared] log lines above for errors."
        )

    return process, found["value"]
