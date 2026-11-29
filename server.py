#!/usr/bin/env python3
"""AI Coaching Chatbot - a small local server for the Muse Wonder API.

Serves the web page in ./public and forwards chat turns to Meta's Responses API
(https://api.meta.ai/v1/responses). The API key is read from .env on the server and
never sent to the browser. The role-play and coach prompts also stay on the server,
so the page cannot be used as an open proxy for arbitrary prompts.

Standard library only: run with `python3 server.py`.
"""

import json
import mimetypes
import os
import re
import sys
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PUBLIC = ROOT / "public"
ENV_FILE = ROOT / ".env"
API_URL = "https://api.meta.ai/v1/responses"

MAX_TURNS = 60          # messages kept per conversation
MAX_CHARS = 4000        # characters per message
DEFAULTS = {
    "MUSE_MODEL": "muse-wonder-1.0",
    "MUSE_CHAT_EFFORT": "low",         # minimal | low | medium | high | xhigh | max
    "MUSE_FEEDBACK_EFFORT": "medium",
    "HOST": "127.0.0.1",
    "PORT": "8000",
}
EFFORTS = {"minimal", "low", "medium", "high", "xhigh", "max"}

DATA = json.loads((ROOT / "scenarios.json").read_text(encoding="utf-8"))
SCENARIOS = {s["id"]: s for s in DATA["scenarios"]}
COACH_SYSTEM = DATA["coach_system"]
STAGE_DIRECTION = "(The manager has asked you in for a one-to-one conversation.)"


def load_env():
    """Read .env on every call, so a new key works without restarting the server.
    Real environment variables win over .env (the usual dotenv rule)."""
    cfg = dict(DEFAULTS)
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            v = v.strip().strip('"').strip("'")
            if v:
                cfg[k.strip()] = v
    for key in list(DEFAULTS) + ["MODEL_API_KEY"]:
        if os.environ.get(key):
            cfg[key] = os.environ[key]
    key = cfg.get("MODEL_API_KEY", "")
    cfg["MODEL_API_KEY"] = "" if key.startswith("your-") else key
    return cfg


def text_item(role, text):
    kind = "output_text" if role == "assistant" else "input_text"
    return {"role": role, "content": [{"type": kind, "text": text}]}


def extract_text(data):
    if isinstance(data.get("output_text"), str) and data["output_text"].strip():
        text = data["output_text"]
    else:
        parts = []
        for item in data.get("output") or []:
            if item.get("type") == "message" and item.get("role") == "assistant":
                for block in item.get("content") or []:
                    if block.get("type") == "output_text":
                        parts.append(block.get("text", ""))
        text = "".join(parts)
    return re.sub(r"<think>[\s\S]*?</think>", "", text).strip()


class MuseError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def call_muse(instructions, input_items, effort_key):
    cfg = load_env()
    if not cfg["MODEL_API_KEY"]:
        raise MuseError(503, "No API key yet. Open the .env file, paste your Muse API key after MODEL_API_KEY=, save, then try again.")
    effort = cfg[effort_key] if cfg[effort_key] in EFFORTS else DEFAULTS[effort_key]
    payload = {
        "model": cfg["MUSE_MODEL"],
        "instructions": instructions,
        "input": input_items,
        "reasoning": {"effort": effort},
        "store": False,
        "stream": False,
    }
    req = urllib.request.Request(
        API_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {cfg['MODEL_API_KEY']}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as res:
            data = json.loads(res.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            detail = json.loads(e.read().decode("utf-8")).get("error", {})
            detail = detail.get("message") if isinstance(detail, dict) else str(detail)
        except Exception:
            detail = ""
        friendly = {
            401: "The Muse API rejected the key. Check MODEL_API_KEY in .env.",
            402: "Your Muse API team has a billing issue. Resolve it at https://dev.meta.ai/billing, then try again.",
            403: "This key is not allowed to use the model. Check your Muse API access.",
            429: "Rate limit or quota reached on the Muse API. Wait a moment and try again.",
        }.get(e.code, f"The Muse API returned an error ({e.code}).")
        raise MuseError(502, f"{friendly} {detail}".strip())
    except (urllib.error.URLError, TimeoutError) as e:
        raise MuseError(502, f"Could not reach the Muse API: {getattr(e, 'reason', e)}")

    text = extract_text(data)
    if not text:
        status = data.get("status")
        raise MuseError(502, f"The Muse API returned no text (status: {status}). Please try again.")
    return text


def clean_messages(raw):
    if not isinstance(raw, list):
        raise MuseError(400, "messages must be a list")
    out = []
    for m in raw[-MAX_TURNS:]:
        role = m.get("role") if isinstance(m, dict) else None
        content = m.get("content") if isinstance(m, dict) else None
        if role not in ("user", "assistant") or not isinstance(content, str) or not content.strip():
            continue
        out.append({"role": role, "content": content.strip()[:MAX_CHARS]})
    return out


def get_scenario(body):
    sc = SCENARIOS.get(body.get("scenario"))
    if not sc:
        raise MuseError(400, "Unknown scenario")
    return sc


def handle_chat(body):
    sc = get_scenario(body)
    msgs = clean_messages(body.get("messages"))
    if not msgs or msgs[-1]["role"] != "user":
        raise MuseError(400, "The last message must come from the manager.")
    items = [text_item("user", STAGE_DIRECTION)] + [text_item(m["role"], m["content"]) for m in msgs]
    return {"reply": call_muse(sc["system"], items, "MUSE_CHAT_EFFORT")}


def handle_feedback(body):
    sc = get_scenario(body)
    msgs = clean_messages(body.get("messages"))
    if sum(1 for m in msgs if m["role"] == "user") < 2:
        raise MuseError(400, "Send at least two messages as the manager before asking for feedback.")
    transcript = "\n\n".join(
        ("MANAGER: " if m["role"] == "user" else f"STAFF ({sc['name']}, {sc['role']}): ") + m["content"] for m in msgs
    )
    items = [text_item("user", f"Scenario: {sc['name']}, {sc['role']}.\n\nTranscript:\n\n{transcript}")]
    return {"feedback": call_muse(COACH_SYSTEM, items, "MUSE_FEEDBACK_EFFORT")}


def handle_config():
    cfg = load_env()
    public = [{k: s[k] for k in ("id", "name", "role", "desc", "emotion", "opener")} for s in DATA["scenarios"]]
    return {"model": cfg["MUSE_MODEL"], "keySet": bool(cfg["MODEL_API_KEY"]), "scenarios": public}


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(PUBLIC), **kwargs)

    def send_json(self, status, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.split("?")[0] == "/api/config":
            return self.send_json(200, handle_config())
        return super().do_GET()

    def do_POST(self):
        routes = {"/api/chat": handle_chat, "/api/feedback": handle_feedback}
        route = routes.get(self.path.split("?")[0])
        if not route:
            return self.send_json(404, {"error": "Not found"})
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 1_000_000:
                raise MuseError(413, "Request too large")
            body = json.loads(self.rfile.read(length) or b"{}")
            return self.send_json(200, route(body))
        except MuseError as e:
            return self.send_json(e.status, {"error": str(e)})
        except json.JSONDecodeError:
            return self.send_json(400, {"error": "Invalid JSON"})

    def log_message(self, fmt, *args):
        sys.stderr.write("%s  %s\n" % (self.log_date_time_string(), fmt % args))


def main():
    mimetypes.add_type("text/javascript", ".js")
    cfg = load_env()
    host, port = cfg["HOST"], int(cfg["PORT"])
    server = ThreadingHTTPServer((host, port), Handler)
    print(f"AI Coaching Chatbot running at http://{'localhost' if host in ('127.0.0.1', '0.0.0.0') else host}:{port}", flush=True)
    print(f"Model: {cfg['MUSE_MODEL']}  |  API key in .env: {'yes' if cfg['MODEL_API_KEY'] else 'NOT SET - add MODEL_API_KEY to .env'}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
