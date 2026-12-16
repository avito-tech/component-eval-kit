"""Local web server and SQLite storage for the pizza chat."""

import argparse
import json
import re
import sqlite3
from contextlib import closing
from hashlib import sha256
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit
from uuid import uuid4

from bot import Conversation, OrderRejected, is_confirmation, rule_interpret
from local_model import DEFAULT_MODEL, DEFAULT_MODEL_PORT, LocalModel


ROOT = Path(__file__).resolve().parent
FILES = {
    "/": ("index.html", "text/html"),
    "/styles.css": ("styles.css", "text/css"),
    "/client.js": ("client.js", "text/javascript"),
}


class ChatChanged(Exception):
    """The message was based on an older conversation state."""


class Store:
    def __init__(self, path, interpret=rule_interpret):
        self.path = path
        self.interpret = interpret
        with closing(self.connect()) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS conversations (
                    id TEXT PRIMARY KEY,
                    state TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS orders (
                    id INTEGER PRIMARY KEY,
                    conversation_id TEXT NOT NULL UNIQUE REFERENCES conversations(id),
                    items TEXT NOT NULL
                );
            """)

    def connect(self):
        db = sqlite3.connect(self.path, isolation_level=None)
        db.execute("PRAGMA foreign_keys = ON")
        return db

    def chat(self, session, message=None, fresh=False, *, revision=None):
        with closing(self.connect()) as db:
            db.execute("BEGIN")
            row = self.state(db, session) if not fresh else None
            order = self.order(db, session) if row else None
            db.commit()

            serialized = row[0] if row else None
            conversation = Conversation.from_dict(json.loads(serialized)) if row else Conversation()
            confirm = message is not None and is_confirmation(message)
            if message is not None and not confirm:
                conversation.turn(message, order, None, self.interpret)

            if row is None or message is not None:
                db.execute("BEGIN IMMEDIATE")
                current = self.state(db, session) if row else None
                if confirm and (current is None or revision != self.revision(session, current[0])):
                    order = self.order(db, session) if current else None
                    if order is None:
                        raise ChatChanged
                    # Acknowledge an already placed order without placing a second one.
                    conversation = Conversation.from_dict(json.loads(current[0]))
                elif current != row:
                    raise ChatChanged

                if confirm:
                    conversation.turn(
                        message, order, lambda items: self.place_order(db, session, items)
                    )
                    order = self.order(db, session)

                serialized = json.dumps(conversation.to_dict(), ensure_ascii=False)
                if row is None:
                    session = uuid4().hex
                    db.execute("INSERT INTO conversations VALUES (?, ?)", (session, serialized))
                else:
                    db.execute(
                        "UPDATE conversations SET state = ? WHERE id = ?",
                        (serialized, session),
                    )
                db.commit()

        return session, {
            "messages": conversation.messages,
            "cart": conversation.cart,
            "total": sum(item["qty"] for item in conversation.cart),
            "order": order,
            "revision": self.revision(session, serialized),
        }

    @staticmethod
    def revision(session, serialized):
        return sha256(f"{session}:{serialized}".encode()).hexdigest()

    @staticmethod
    def state(db, session):
        return db.execute("SELECT state FROM conversations WHERE id = ?", (session,)).fetchone()

    @staticmethod
    def place_order(db, session, items):
        try:
            row = db.execute(
                "INSERT INTO orders (conversation_id, items) VALUES (?, ?)",
                (session, json.dumps(items)),
            )
        except sqlite3.Error as error:
            raise OrderRejected from error
        return {"id": row.lastrowid, "items": items}

    @staticmethod
    def order(db, session):
        row = db.execute("SELECT id, items FROM orders WHERE conversation_id = ?", (session,)).fetchone()
        return {"id": row[0], "items": json.loads(row[1])} if row else None


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path in FILES:
            filename, mime = FILES[path]
            self.send_body(200, (ROOT / "web" / filename).read_bytes(), mime)
        elif self.path == "/api/chat":
            self.chat()
        else:
            self.json_response(404, {"error": "Page not found."})

    def do_POST(self):
        if self.path == "/api/new":
            self.chat(fresh=True)
        elif self.path == "/api/chat":
            try:
                length = int(self.headers.get("Content-Length", 0))
                if not 1 <= length <= 8192:
                    raise ValueError
                data = json.loads(self.rfile.read(length))
                message = data.get("message") if isinstance(data, dict) else None
                if not isinstance(message, str) or not 1 <= len(message.strip()) <= 800:
                    raise ValueError
            except (ValueError, UnicodeError, RecursionError):
                self.json_response(400, {"error": "Enter a message of 1–800 characters."})
                return
            self.chat(message=message.strip(), revision=data.get("revision"))
        else:
            self.json_response(404, {"error": "Page not found."})

    def chat(self, message=None, fresh=False, *, revision=None):
        cookie = SimpleCookie(self.headers.get("Cookie", ""))
        session = cookie["pizza_chat"].value if "pizza_chat" in cookie else None
        if session and not re.fullmatch("[0-9a-f]{32}", session):
            session = None
        try:
            session, state = self.server.store.chat(session, message, fresh, revision=revision)
        except ChatChanged:
            self.json_response(409, {"error": "This chat changed in another tab. Reload to review the current cart."})
            return
        except sqlite3.Error:
            self.json_response(503, {"error": "The local database is unavailable. Please try again."})
            return
        self.json_response(200, state, f"pizza_chat={session}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000")

    def json_response(self, status, payload, cookie=None):
        self.send_body(status, json.dumps(payload, ensure_ascii=False).encode(), "application/json", cookie)

    def send_body(self, status, body, mime, cookie=None):
        self.send_response(status)
        self.send_header("Content-Type", f"{mime}; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(body)


def main():
    parser = argparse.ArgumentParser(description="Run the pizza chat on localhost.")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--db", type=Path, default=ROOT / "pizza.sqlite3")
    parser.add_argument("--model", default=DEFAULT_MODEL, help="local model alias")
    parser.add_argument("--model-port", type=int, default=DEFAULT_MODEL_PORT, help="localhost llama-server port")
    parser.add_argument("--rules-only", action="store_true", help="run without a local model")
    args = parser.parse_args()
    interpret = rule_interpret if args.rules_only else LocalModel(args.model, args.model_port)
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.store = Store(args.db, interpret)
        print(f"Interpreter: {'rules only' if args.rules_only else args.model}", flush=True)
        print(f"Pizza chat at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
