#!/usr/bin/env python3
"""Whobee FPV - an FPV video receiver for the Legion Go S. Made by Whobeefpv & Claude.

Runs fpvDROID's radio (through bin/whobee_rx, or bin/whobee_sim in demo mode) and serves the app's page on
http://127.0.0.1:8766: the picture over a WebSocket (newest frame only, for the lowest delay), the radio's
status over server-sent events, commands over POST. Records DVR video with ffmpeg.
"""
import base64
import datetime
import hashlib
import json
import os
import struct
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
PORT = 8766
SETTINGS_FILE = os.path.join(HERE, "settings.json")
DVR_DIR = os.path.expanduser("~/Videos/Whobee FPV")
DEMOS = {"analog": os.path.join(HERE, "demo", "r4.cs16"), "hdzero": os.path.join(HERE, "demo", "hdz.cs16")}
MAGIC = 0x31464257  # "WBF1"


def load_settings():
    cfg = {"demo": True, "demo_kind": "analog", "last_mhz": 5769.0, "last_kind": "analog", "aspect": "4:3"}
    try:
        with open(SETTINGS_FILE) as f:
            cfg.update(json.load(f))
    except (OSError, ValueError):
        pass
    return cfg


def save_settings(cfg):
    try:
        with open(SETTINGS_FILE, "w") as f:
            json.dump(cfg, f)
    except OSError:
        pass


class Receiver:
    """Owns the bridge process: its pictures, its status and the commands sent to it."""

    def __init__(self):
        self.cfg = load_settings()
        self.lock = threading.Lock()
        self.frame_cv = threading.Condition()
        self.frame = None            # (seq, width, height, bytes)
        self.seq = 0
        self.status = {"open": False, "error": "starting..."}
        self.spectrum = None
        self.log = []                # recent radio log lines
        self.proc = None
        self.gen = 0                 # bumps on every bridge (re)start
        self.dvr = None              # ffmpeg process while recording
        self.dvr_path = ""
        self.dvr_size = None
        self.dvr_started = 0.0
        self.fps_times = []
        self.start()

    # ---- the bridge -------------------------------------------------
    def start(self):
        with self.lock:
            self._stop_proc()
            demo = self.cfg.get("demo")
            exe = os.path.join(HERE, "bin", "whobee_sim" if demo else "whobee_rx")
            env = dict(os.environ)
            args = [exe]
            if demo:
                kind = self.cfg.get("demo_kind", "analog")
                env["KP_SIM_FILE"] = DEMOS.get(kind, DEMOS["analog"])
                args += ["--watch", "5769"] + (["--hdz"] if kind == "hdzero" else [])
            elif self.cfg.get("last_mhz"):
                args += ["--watch", str(self.cfg["last_mhz"])] + (["--hdz"] if self.cfg.get("last_kind") == "hdzero" else [])
            self.gen += 1
            self.status = {"open": False, "error": "starting the receiver..."}
            self.spectrum = None
            try:
                self.proc = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                             stderr=subprocess.PIPE, env=env, bufsize=0)
            except OSError as e:
                self.proc = None
                self.status = {"open": False, "error": f"can't start the receiver: {e}"}
                return
            gen = self.gen
            threading.Thread(target=self._read_frames, args=(self.proc, gen), daemon=True).start()
            threading.Thread(target=self._read_status, args=(self.proc, gen), daemon=True).start()

    def _stop_proc(self):
        p = self.proc
        self.proc = None
        if p and p.poll() is None:
            try:
                p.stdin.write(b"quit\n")
                p.stdin.flush()
                p.wait(timeout=4)
            except (OSError, subprocess.TimeoutExpired):
                p.kill()

    def command(self, line):
        with self.lock:
            p = self.proc
        if not p or p.poll() is not None:
            return False
        try:
            p.stdin.write((line.strip() + "\n").encode())
            p.stdin.flush()
            return True
        except OSError:
            return False

    def _read_frames(self, proc, gen):
        out = proc.stdout
        while True:
            hdr = self._read_exact(out, 16)
            if not hdr:
                break
            magic, w, h, _ = struct.unpack("<4I", hdr)
            if magic != MAGIC or not (0 < w <= 4096 and 0 < h <= 4096):
                break
            data = self._read_exact(out, w * h * 4)
            if not data:
                break
            now = time.monotonic()
            with self.frame_cv:
                self.seq += 1
                self.frame = (self.seq, w, h, data)
                self.fps_times = [t for t in self.fps_times if now - t < 1.0] + [now]
                self.frame_cv.notify_all()
            self._dvr_write(w, h, data)
        if gen == self.gen:
            with self.lock:
                self.status = {"open": False, "error": "receiver stopped, restarting..."}
            time.sleep(2)
            if gen == self.gen:
                self.start()

    @staticmethod
    def _read_exact(f, n):
        buf = bytearray()
        while len(buf) < n:
            chunk = f.read(n - len(buf))
            if not chunk:
                return None
            buf += chunk
        return bytes(buf)

    def _read_status(self, proc, gen):
        for raw in proc.stderr:
            if gen != self.gen:
                break
            line = raw.decode("utf-8", "replace").rstrip("\n")
            if line.startswith("S "):
                try:
                    st = json.loads(line[2:])
                except ValueError:
                    continue
                with self.lock:
                    self.status = st
                    if st.get("mode") == "watch" and st.get("watch_hz"):
                        mhz = round(st["watch_hz"] / 1e6, 1)
                        kind = "hdzero" if st.get("kind") == "hdzero" else "analog"
                        if not self.cfg.get("demo") and (mhz, kind) != (self.cfg.get("last_mhz"), self.cfg.get("last_kind")):
                            self.cfg["last_mhz"], self.cfg["last_kind"] = mhz, kind
                            save_settings(self.cfg)
            elif line.startswith("P "):
                try:
                    sp = json.loads(line[2:])
                except ValueError:
                    continue
                with self.lock:
                    self.spectrum = sp
            elif line.startswith("E ") or line.startswith("O ") or line.startswith("[fpvdroid I]"):
                with self.lock:
                    self.log = (self.log + [line.split("] ", 1)[-1] if line.startswith("[") else line[2:]])[-30:]

    # ---- DVR --------------------------------------------------------
    def dvr_toggle(self):
        with self.lock:
            if self.dvr:
                self._dvr_stop()
                return False
            os.makedirs(DVR_DIR, exist_ok=True)
            self.dvr_path = os.path.join(DVR_DIR, datetime.datetime.now().strftime("DVR %Y-%m-%d %H-%M-%S.mp4"))
            self.dvr_size = None        # opened on the next frame, at its size
            self.dvr = "pending"
            self.dvr_started = time.time()
            return True

    def _dvr_write(self, w, h, data):
        d = self.dvr
        if not d:
            return
        if d == "pending" or self.dvr_size != (w, h):
            with self.lock:
                if self.dvr and self.dvr != "pending":
                    self._dvr_close_proc()
                if not self.dvr:
                    return
                if self.dvr_size and self.dvr_size != (w, h):   # picture size changed: start a new file
                    base, ext = os.path.splitext(self.dvr_path)
                    self.dvr_path = base + datetime.datetime.now().strftime(" %H-%M-%S") + ext
                rate = (self.status.get("video") or {}).get("rate") or 60
                try:
                    self.dvr = subprocess.Popen(
                        ["ffmpeg", "-loglevel", "error", "-y", "-f", "rawvideo", "-pixel_format", "rgb0",
                         "-video_size", f"{w}x{h}", "-framerate", f"{rate:.3f}", "-i", "-",
                         "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
                         "-movflags", "+faststart", self.dvr_path],
                        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                    self.dvr_size = (w, h)
                except OSError:
                    self.dvr = None
                    return
                d = self.dvr
        try:
            d.stdin.write(data)
        except (OSError, AttributeError):
            with self.lock:
                self._dvr_stop()

    def _dvr_close_proc(self):
        d = self.dvr
        if d and d != "pending":
            try:
                d.stdin.close()
                d.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                d.kill()

    def _dvr_stop(self):
        self._dvr_close_proc()
        self.dvr = None

    # ---- for the page -----------------------------------------------
    def snapshot(self):
        with self.lock:
            fps = len(self.fps_times)
            return {
                "status": self.status,
                "spectrum": self.spectrum,
                "log": self.log[-8:],
                "demo": bool(self.cfg.get("demo")),
                "demo_kind": self.cfg.get("demo_kind", "analog"),
                "aspect": self.cfg.get("aspect", "4:3"),
                "dvr": bool(self.dvr),
                "dvr_secs": round(time.time() - self.dvr_started) if self.dvr else 0,
                "dvr_dir": DVR_DIR,
                "shown_fps": fps,
                "ws": dict(WS_STATS),
                "ver": VERSION,
            }


RX = None
VERSION = str(time.time())   # changes on every start: open pages reload to pick up updates
WS_STATS = {"clients": 0, "sent": 0, "err": ""}
LAST_CLIENT = [time.monotonic()]
IDLE_EXIT = 25      # seconds with no window open before the receiver shuts itself down


def idle_watch(server):
    while True:
        time.sleep(5)
        if time.monotonic() - LAST_CLIENT[0] > IDLE_EXIT:
            server.shutdown()
            return


def ws_accept_key(key):
    return base64.b64encode(hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode()).digest()).decode()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        if os.environ.get("WHOBEE_DEBUG"):
            sys.stderr.write("%s %s\n" % (self.address_string(), fmt % a))

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            with open(os.path.join(HERE, "index.html"), "rb") as f:
                self._send(200, f.read(), "text/html; charset=utf-8")
        elif path in ("/bee.svg", "/bee-fly.svg"):
            with open(os.path.join(HERE, path[1:]), "rb") as f:
                self._send(200, f.read(), "image/svg+xml")
        elif path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                while True:
                    LAST_CLIENT[0] = time.monotonic()
                    self.wfile.write(f"data: {json.dumps(RX.snapshot())}\n\n".encode())
                    self.wfile.flush()
                    time.sleep(0.25)
            except OSError:
                return
        elif path == "/video":
            self._video()
        elif path == "/mini":
            st = RX.status or {}
            v = st.get("video") or {}
            body = json.dumps({
                "running": True, "open": bool(st.get("open")), "mode": st.get("mode"),
                "mhz": round(st["watch_hz"] / 1e6, 1) if st.get("watch_hz") else None,
                "kind": st.get("kind"), "snr": st.get("snr_db"), "locked": bool(v.get("locked")),
                "std": v.get("std"), "demo": bool(RX.cfg.get("demo")), "error": st.get("error", ""),
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
        else:
            self._send(404, b"not found", "text/plain")

    def _video(self):
        """WebSocket: each message is uint32 width, uint32 height, then the RGBx picture. Newest frame only.
        ?fps=N sends at most N pictures a second (a small preview doesn't need them all)."""
        q = self.path.split("?", 1)[1] if "?" in self.path else ""
        try:
            max_fps = float(dict(kv.split("=", 1) for kv in q.split("&") if "=" in kv).get("fps", 0))
        except ValueError:
            max_fps = 0
        gap = 1.0 / max_fps if max_fps > 0 else 0
        next_at = 0.0
        key = self.headers.get("Sec-WebSocket-Key")
        if not key:
            return self._send(400, b"websocket only", "text/plain")
        self.send_response(101)
        self.send_header("Upgrade", "websocket")
        self.send_header("Connection", "Upgrade")
        self.send_header("Sec-WebSocket-Accept", ws_accept_key(key))
        self.end_headers()
        self.wfile.flush()
        closed = threading.Event()

        def drain():   # read (and drop) what the page sends, to notice when it closes
            try:
                while not closed.is_set():
                    if not self.rfile.read(1):
                        break
            except OSError:
                pass
            closed.set()
        threading.Thread(target=drain, daemon=True).start()
        last = 0
        WS_STATS["clients"] += 1
        try:
            while not closed.is_set():
                with RX.frame_cv:
                    RX.frame_cv.wait_for(lambda: (RX.frame and RX.frame[0] != last) or closed.is_set(), timeout=0.5)
                    fr = RX.frame
                if not fr or fr[0] == last:
                    continue
                if gap:
                    now = time.monotonic()
                    if now < next_at:
                        time.sleep(next_at - now)
                        continue
                    next_at = now + gap
                last, w, h, data = fr
                payload_len = 8 + len(data)
                head = bytes([0x82, 127]) + struct.pack(">Q", payload_len)
                self.wfile.write(head + struct.pack("<II", w, h))
                self.wfile.write(data)
                self.wfile.flush()
                WS_STATS["sent"] += 1
        except OSError as e:
            WS_STATS["err"] = repr(e)
        WS_STATS["clients"] -= 1
        closed.set()
        self.close_connection = True

    def do_POST(self):
        path = self.path.split("?")[0]
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n).decode() if n else ""
        parts = [p for p in path.split("/") if p]
        ok = True
        if parts[:1] == ["cmd"] and len(parts) >= 2:
            # /cmd/scan, /cmd/watch/5769, /cmd/watch/5769/hdz, /cmd/sweep/5300/6000, /cmd/idle, /cmd/gain/auto
            line = " ".join(parts[1:])
            if parts[1] in ("scan", "watch", "sweep", "idle", "gain"):
                ok = RX.command(line)
            else:
                ok = False
        elif parts == ["dvr"]:
            RX.dvr_toggle()
        elif parts[:1] == ["demo"] and len(parts) == 2:
            on = parts[1] != "off"
            RX.cfg["demo"] = on
            if parts[1] in ("analog", "hdzero"):
                RX.cfg["demo_kind"] = parts[1]
            save_settings(RX.cfg)
            RX.start()
        elif parts[:1] == ["aspect"] and len(parts) == 2:
            RX.cfg["aspect"] = "16:9" if parts[1] == "16x9" else "4:3"
            save_settings(RX.cfg)
        elif parts == ["opendvr"]:
            os.makedirs(DVR_DIR, exist_ok=True)
            subprocess.Popen(["xdg-open", DVR_DIR], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        else:
            ok = False
        self._send(200 if ok else 400, b"ok" if ok else b"bad command", "text/plain")


def main():
    global RX
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    except OSError:
        print("Whobee FPV is already running.")
        return 0
    server.daemon_threads = True
    RX = Receiver()
    threading.Thread(target=idle_watch, args=(server,), daemon=True).start()
    print(f"Whobee FPV on http://127.0.0.1:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        with RX.lock:
            RX._dvr_stop()
            RX._stop_proc()
    return 0


if __name__ == "__main__":
    sys.exit(main())
