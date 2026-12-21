#!/usr/bin/env python3
"""
Área de Transferência Web (LAN Clipboard)
Servidor HTTP leve, sem dependências externas, para compartilhar textos
entre dispositivos na mesma rede local.
"""

from __future__ import annotations

import argparse
import json
import os
import socket
import sys
import threading
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent
INDEX_FILE = BASE_DIR / "index.html"

DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 8000
DEFAULT_MAX_SIZE = 5 * 1024 * 1024  # 5 MB
DEFAULT_HISTORY_LIMIT = 15


class ClipboardStore:
    """Armazenamento thread-safe em memória com controle de versão e histórico."""

    def __init__(self, history_limit: int = DEFAULT_HISTORY_LIMIT) -> None:
        self._lock = threading.Lock()
        self._text: str = ""
        self._version: int = 0
        self._updated_at: str | None = None
        self._updated_by: str | None = None
        self._history_limit = max(0, history_limit)
        self._history: list[dict] = []

    def get_state(self) -> dict:
        with self._lock:
            return {
                "text": self._text,
                "version": self._version,
                "updated_at": self._updated_at,
                "updated_by": self._updated_by,
                "length": len(self._text),
                "history": list(self._history),
            }

    def get_text(self) -> str:
        with self._lock:
            return self._text

    def set_text(self, text: str, client_ip: str = "") -> dict:
        with self._lock:
            now = datetime.now(timezone.utc).isoformat()
            previous = self._text

            if previous and previous != text and self._history_limit > 0:
                self._push_history(previous, self._updated_at or now, self._updated_by or "")

            self._text = text
            self._version += 1
            self._updated_at = now
            self._updated_by = client_ip

            return {
                "text": self._text,
                "version": self._version,
                "updated_at": self._updated_at,
                "updated_by": self._updated_by,
                "length": len(self._text),
                "history": list(self._history),
            }

    def clear(self, client_ip: str = "") -> dict:
        return self.set_text("", client_ip=client_ip)

    def _push_history(self, text: str, timestamp: str, author: str) -> None:
        # Remove duplicatas idênticas antes de inserir no topo
        self._history = [item for item in self._history if item["text"] != text]
        self._history.insert(
            0,
            {
                "text": text,
                "saved_at": timestamp,
                "author": author,
                "length": len(text),
            },
        )
        del self._history[self._history_limit :]


class ClipboardServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(
        self,
        server_address: tuple[str, int],
        handler_class: type[BaseHTTPRequestHandler],
        *,
        store: ClipboardStore,
        max_size: int,
        lan_ip: str,
        quiet: bool = False,
    ) -> None:
        super().__init__(server_address, handler_class)
        self.store = store
        self.max_size = max_size
        self.lan_ip = lan_ip
        self.quiet = quiet


class ClipboardHandler(BaseHTTPRequestHandler):
    server: ClipboardServer

    def log_message(self, format: str, *args) -> None:
        if self.server.quiet:
            return
        # Oculta logs repetitivos de polling para manter o terminal limpo
        if args and isinstance(args[0], str) and "GET /api/clipboard" in args[0]:
            return
        timestamp = datetime.now().strftime("%H:%M:%S")
        sys.stdout.write(f"[{timestamp}] {self.client_address[0]} - {format % args}\n")
        sys.stdout.flush()

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        *,
        no_cache: bool = True,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        if no_cache:
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, status: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, data, "application/json; charset=utf-8")

    def _send_text(self, status: int, text: str) -> None:
        self._send_bytes(status, text.encode("utf-8"), "text/plain; charset=utf-8")

    def _read_body(self) -> tuple[bytes | None, int | None]:
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            return b"", None
        try:
            content_length = int(raw_length)
        except ValueError:
            return None, HTTPStatus.BAD_REQUEST

        if content_length < 0:
            return None, HTTPStatus.BAD_REQUEST
        if content_length > self.server.max_size:
            return None, HTTPStatus.REQUEST_ENTITY_TOO_LARGE

        return self.rfile.read(content_length), None

    def do_GET(self) -> None:
        path = urlparse(self.path).path

        if path in ("/", "/index.html"):
            if not INDEX_FILE.is_file():
                self._send_text(HTTPStatus.NOT_FOUND, "index.html não encontrado.")
                return
            html = INDEX_FILE.read_bytes()
            self._send_bytes(HTTPStatus.OK, html, "text/html; charset=utf-8", no_cache=False)
            return

        if path == "/api/clipboard":
            self._send_json(HTTPStatus.OK, self.server.store.get_state())
            return

        if path == "/api/text":
            self._send_text(HTTPStatus.OK, self.server.store.get_text())
            return

        if path == "/api/info":
            port = self.server.server_port
            self._send_json(
                HTTPStatus.OK,
                {
                    "lan_ip": self.server.lan_ip,
                    "port": port,
                    "lan_url": f"http://{self.server.lan_ip}:{port}",
                    "local_url": f"http://localhost:{port}",
                    "max_size": self.server.max_size,
                },
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Rota não encontrada."})

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        if path not in ("/api/clipboard", "/api/text"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Rota não encontrada."})
            return

        raw_body, err_status = self._read_body()
        if err_status is not None or raw_body is None:
            msg = (
                f"Conteúdo excede o limite máximo de {self.server.max_size // (1024 * 1024)} MB."
                if err_status == HTTPStatus.REQUEST_ENTITY_TOO_LARGE
                else "Cabeçalho Content-Length inválido."
            )
            self._send_json(err_status or HTTPStatus.BAD_REQUEST, {"error": msg})
            return

        try:
            decoded = raw_body.decode("utf-8")
        except UnicodeDecodeError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "O texto precisa estar em UTF-8 válido."})
            return

        content_type = (self.headers.get("Content-Type") or "").lower()
        if "application/json" in content_type:
            try:
                payload = json.loads(decoded) if decoded else {}
            except json.JSONDecodeError:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "JSON inválido."})
                return
            if not isinstance(payload, dict) or not isinstance(payload.get("text"), str):
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Campo 'text' (string) é obrigatório."})
                return
            text = payload["text"]
        else:
            text = decoded

        state = self.server.store.set_text(text, client_ip=self.client_address[0])
        if path == "/api/text":
            self._send_text(HTTPStatus.OK, "OK")
        else:
            self._send_json(HTTPStatus.OK, state)

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        if path not in ("/api/clipboard", "/api/text"):
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Rota não encontrada."})
            return

        state = self.server.store.clear(client_ip=self.client_address[0])
        self._send_json(HTTPStatus.OK, state)


def detect_lan_ip() -> str:
    """Descobre o IP local da máquina na rede sem enviar pacotes externos."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.connect(("8.8.8.8", 80))
            return sock.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Servidor de Área de Transferência Web para rede local (LAN)."
    )
    parser.add_argument(
        "-p",
        "--port",
        type=int,
        default=int(os.environ.get("PORT", DEFAULT_PORT)),
        help=f"Porta HTTP do servidor (padrão: {DEFAULT_PORT}).",
    )
    parser.add_argument(
        "--host",
        default=os.environ.get("HOST", DEFAULT_HOST),
        help=f"Endereço de bind do servidor (padrão: {DEFAULT_HOST}).",
    )
    parser.add_argument(
        "--max-size-mb",
        type=int,
        default=5,
        help="Tamanho máximo do texto em MB (padrão: 5).",
    )
    parser.add_argument(
        "--history",
        type=int,
        default=DEFAULT_HISTORY_LIMIT,
        help=f"Quantidade máxima de itens no histórico em memória (padrão: {DEFAULT_HISTORY_LIMIT}).",
    )
    parser.add_argument(
        "-q",
        "--quiet",
        action="store_true",
        help="Oculta logs de requisições HTTP.",
    )
    return parser.parse_args()


def print_banner(host: str, port: int, lan_ip: str, max_size_mb: int, history_limit: int) -> None:
    local_url = f"http://localhost:{port}"
    lan_url = f"http://{lan_ip}:{port}"
    print("=" * 56)
    print("  📋 Área de Transferência Web (LAN Clipboard)")
    print("=" * 56)
    print(f"  • Acesso local : {local_url}")
    if host in ("0.0.0.0", "::", ""):
        print(f"  • Acesso rede  : {lan_url}")
    else:
        print(f"  • Acesso host  : http://{host}:{port}")
    print(f"  • Limite texto : {max_size_mb} MB | Histórico: {history_limit} itens")
    print("  • Pressione Ctrl+C para encerrar")
    print("=" * 56)


def main() -> None:
    args = parse_args()
    lan_ip = detect_lan_ip()
    max_size = max(1, args.max_size_mb) * 1024 * 1024
    store = ClipboardStore(history_limit=args.history)

    try:
        server = ClipboardServer(
            (args.host, args.port),
            ClipboardHandler,
            store=store,
            max_size=max_size,
            lan_ip=lan_ip,
            quiet=args.quiet,
        )
    except OSError as exc:
        print(f"Erro ao iniciar servidor na porta {args.port}: {exc}", file=sys.stderr)
        sys.exit(1)

    print_banner(args.host, args.port, lan_ip, max(1, args.max_size_mb), max(0, args.history))

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor encerrado.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
