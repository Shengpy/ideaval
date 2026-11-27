"""Tiny HTTP server: serves the landing page and records real visitor feedback."""

from __future__ import annotations

import csv
import json
import re
import threading
from datetime import datetime, timezone
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")
BOT_UA = re.compile(r"bot|crawl|spider|slurp|preview|facebookexternalhit|headless|python-requests|curl|wget", re.I)
MAX_BODY = 8_000
MIN_SIGNUP_MS = 1500  # a human needs longer than this to read the page and type an email
SIGNUP_FIELDS = ["ts", "email", "tier", "where", "source", "campaign", "variant", "vid", "consent"]
EVENT_FIELDS = {"ts", "event", "vid", "source", "campaign", "variant", "tier", "where", "answer", "email"}
_lock = threading.Lock()


def _clip(v, n=200) -> str:
    return str(v or "")[:n]


def append_signup(path: Path, row: dict) -> None:
    """Append to signups.csv, keeping whatever header an existing file already has."""
    fields = SIGNUP_FIELDS
    if path.exists():
        with open(path, encoding="utf-8") as f:
            fields = next(csv.reader(f), None) or SIGNUP_FIELDS
    new = not path.exists()
    with open(path, "a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)


class Handler(SimpleHTTPRequestHandler):
    data_dir: Path

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(204)
        self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > MAX_BODY:
            return self._reply(413)
        try:
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError
        except ValueError:
            return self._reply(400)
        data["ts"] = datetime.now(timezone.utc).isoformat(timespec="seconds")  # trust server clock

        if BOT_UA.search(self.headers.get("User-Agent") or ""):
            return self._reject("bot_user_agent", data)

        if self.path == "/api/event":
            row = {k: _clip(v) for k, v in data.items() if k in EVENT_FIELDS}
            if not row.get("event"):
                return self._reply(400)
            self._append_jsonl("events.jsonl", row)
            return self._reply(204)

        if self.path == "/api/signup":
            email = _clip(data.get("email"), 320).strip().lower()
            if not EMAIL.match(email):
                return self._reply(400)
            if data.get("consent") is not True:
                return self._reply(400)
            # Bots get a 204 too, so they can't tell they were filtered.
            if data.get("website"):
                return self._reject("honeypot", data)
            try:
                ms = int(data.get("ms"))
            except (TypeError, ValueError):
                ms = None
            if ms is not None and ms < MIN_SIGNUP_MS:
                return self._reject("too_fast", data)

            row = {k: _clip(data.get(k)) for k in SIGNUP_FIELDS}
            row["email"], row["consent"] = email, "yes"
            with _lock:
                append_signup(self.data_dir / "signups.csv", row)
            print(f"  + signup: {email} {('[' + row['tier'] + ']') if row['tier'] else ''}", flush=True)
            return self._reply(204)

        self._reply(404)

    def _append_jsonl(self, name: str, row: dict) -> None:
        with _lock, open(self.data_dir / name, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def _reject(self, reason: str, data: dict):
        self._append_jsonl("rejected.jsonl", {"ts": data["ts"], "reason": reason, "path": self.path,
                                              "event": _clip(data.get("event"))})
        self._reply(204)

    def _reply(self, code: int):
        self.send_response(code)
        self.end_headers()

    def log_message(self, fmt, *args):  # keep the console for signups only
        pass


def make_server(project_dir: Path, host: str, port: int) -> ThreadingHTTPServer:
    site = project_dir / "landing"
    data = project_dir / "data"
    data.mkdir(exist_ok=True)
    if not (site / "index.html").exists():
        raise SystemExit("Chưa có landing page. Chạy bước `landing` trước.")
    handler = partial(type("H", (Handler,), {"data_dir": data}), directory=str(site))
    return ThreadingHTTPServer((host, port), handler)


def serve(project_dir: Path, host: str, port: int) -> None:
    httpd = make_server(project_dir, host, port)
    url = f"http://{host}:{port}"
    print(f"Landing page: {url}  (Ctrl+C để dừng)")
    print(f"Tự xem trang mà không bị tính số liệu: mở {url}/?me=1 một lần trên trình duyệt của bạn")
    print(f"Dữ liệu ghi vào: {project_dir / 'data'}", flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng.")


def forget(project_dir: Path, email: str) -> int:
    """Delete everything stored for one email (right-to-erasure request). Returns rows removed."""
    email = email.strip().lower()
    data = project_dir / "data"
    removed = 0
    su = data / "signups.csv"
    with _lock:
        if su.exists():
            with open(su, encoding="utf-8") as f:
                reader = csv.DictReader(f)
                fields, rows = reader.fieldnames or SIGNUP_FIELDS, list(reader)
            keep = [r for r in rows if (r.get("email") or "").lower() != email]
            removed += len(rows) - len(keep)
            with open(su, "w", newline="", encoding="utf-8") as f:
                w = csv.DictWriter(f, fieldnames=fields)
                w.writeheader()
                w.writerows(keep)
        ev = data / "events.jsonl"
        if ev.exists():
            lines = ev.read_text(encoding="utf-8").splitlines()
            def mentions(ln: str) -> bool:
                try:
                    return str(json.loads(ln).get("email", "")).strip().lower() == email
                except (ValueError, AttributeError):
                    return False

            keep_lines = [ln for ln in lines if not mentions(ln)]
            removed += len(lines) - len(keep_lines)
            ev.write_text("".join(ln + "\n" for ln in keep_lines), encoding="utf-8")
    return removed
