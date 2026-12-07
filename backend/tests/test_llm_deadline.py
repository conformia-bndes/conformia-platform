"""Validacao adversarial do prazo de uma chamada LLM contra servidor real em loopback.

Cada cenario mede o tempo real (time.monotonic) e exige elapsed <= orcamento + TOLERANCE.
Nenhum teste contacta provedor externo: o servidor escuta apenas em 127.0.0.1.
"""

import json
import socket
import struct
import threading
import time

import pytest

from app.ai.llm_client import LLMClient, LLMUnavailableError
from app.core.config import settings

# Folga para jitter do escalonador e para o join/abandono da thread de transporte.
TOLERANCE_SECONDS = 0.6
BUDGET_SECONDS = 2.0
HOLD_SECONDS = 30.0  # teto de seguranca dos servidores que "seguram" a conexao


class _Loopback:
    """Servidor HTTP minimo: cada conexao aceita executa o proximo comportamento da lista."""

    def __init__(self, behaviours):
        self._behaviours = list(behaviours)
        self.served = 0
        self._stop = threading.Event()
        self._listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._listener.bind(("127.0.0.1", 0))
        self._listener.listen(16)
        self._listener.settimeout(0.1)
        self.port = self._listener.getsockname()[1]
        self._threads = []
        self._accept_thread = threading.Thread(target=self._accept_loop, daemon=True)
        self._accept_thread.start()

    @property
    def base_url(self):
        return f"http://127.0.0.1:{self.port}/v1"

    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                conn, _ = self._listener.accept()
            except OSError:
                continue
            behaviour = self._behaviours.pop(0) if self._behaviours else ("ok", "ok")
            self.served += 1
            worker = threading.Thread(target=self._handle, args=(conn, behaviour), daemon=True)
            worker.start()
            self._threads.append(worker)

    @staticmethod
    def _read_request(conn):
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = conn.recv(65536)
            if not chunk:
                return
            data += chunk
        head, _, body = data.partition(b"\r\n\r\n")
        length = 0
        for line in head.split(b"\r\n"):
            if line.lower().startswith(b"content-length:"):
                length = int(line.split(b":", 1)[1])
        while len(body) < length:
            chunk = conn.recv(65536)
            if not chunk:
                return
            body += chunk

    def _sleep_or_stop(self, seconds):
        self._stop.wait(seconds)

    def _handle(self, conn, behaviour):
        kind = behaviour[0]
        try:
            with conn:
                if kind == "hold_unread":
                    self._sleep_or_stop(HOLD_SECONDS)
                    return
                self._read_request(conn)
                if kind == "ok":
                    self._send_json(conn, 200, behaviour[1])
                elif kind == "delayed_ok":
                    self._sleep_or_stop(behaviour[1])
                    self._send_json(conn, 200, behaviour[2])
                elif kind == "status":
                    self._send_json(conn, behaviour[1], {"error": {"message": "erro"}})
                elif kind == "hold_headers":
                    self._sleep_or_stop(HOLD_SECONDS)
                elif kind == "delayed_headers_then_stall":
                    # Cabecalhos chegam em `delay`; o corpo nunca termina.
                    self._sleep_or_stop(behaviour[1])
                    self._send_chunked_head(conn)
                    conn.sendall(b"20\r\n" + b'{"choices": [{"message":' + b"\r\n")
                    self._sleep_or_stop(HOLD_SECONDS)
                elif kind == "trickle":
                    self._send_chunked_head(conn)
                    end = time.monotonic() + HOLD_SECONDS
                    while time.monotonic() < end and not self._stop.is_set():
                        conn.sendall(b"1\r\n \r\n")
                        self._sleep_or_stop(0.1)
                elif kind == "partial_close":
                    conn.sendall(
                        b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
                        b"Content-Length: 1000\r\nConnection: close\r\n\r\n"
                        b'{"choices": '
                    )
                elif kind == "reset":
                    conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
        except OSError:
            return

    @staticmethod
    def _send_json(conn, status, payload):
        if isinstance(payload, str):
            body = json.dumps({"choices": [{"message": {"content": payload}}]}).encode()
        else:
            body = json.dumps(payload).encode()
        reason = {200: "OK", 429: "Too Many Requests", 500: "Internal Server Error"}.get(
            status, "Error"
        )
        head = (
            f"HTTP/1.1 {status} {reason}\r\nContent-Type: application/json\r\n"
            f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n"
        ).encode()
        conn.sendall(head + body)

    @staticmethod
    def _send_chunked_head(conn):
        conn.sendall(
            b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\n"
            b"Transfer-Encoding: chunked\r\nConnection: close\r\n\r\n"
        )

    def close(self):
        self._stop.set()
        self._listener.close()
        self._accept_thread.join(timeout=2.0)
        for worker in self._threads:
            worker.join(timeout=2.0)


@pytest.fixture
def loopback_llm(monkeypatch):
    """Configura LLM_BASE_URL para o servidor de teste e garante o encerramento dele."""
    servers = []

    def start(behaviours):
        server = _Loopback(behaviours)
        servers.append(server)
        monkeypatch.setattr(settings, "LLM_BASE_URL", server.base_url)
        return server

    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", BUDGET_SECONDS)
    monkeypatch.setattr(settings, "LLM_MAX_RETRIES", 0)
    yield start
    for server in servers:
        server.close()


def _timed_generate(client, prompt="prompt"):
    started = time.monotonic()
    try:
        client.generate(prompt)
        outcome = None
    except LLMUnavailableError as exc:
        outcome = exc
    return outcome, time.monotonic() - started


def _assert_within_budget(elapsed, budget=BUDGET_SECONDS):
    assert elapsed <= budget + TOLERANCE_SECONDS, f"prazo estourado: {elapsed:.2f}s > {budget}s"


def test_connection_refused_fails_fast(monkeypatch):
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    monkeypatch.setattr(settings, "LLM_BASE_URL", f"http://127.0.0.1:{port}/v1")
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", BUDGET_SECONDS)
    monkeypatch.setattr(settings, "LLM_MAX_RETRIES", 0)

    error, elapsed = _timed_generate(LLMClient(api_key="test-key"))
    assert isinstance(error, LLMUnavailableError)
    _assert_within_budget(elapsed)


def test_connection_reset_fails_within_budget(loopback_llm):
    loopback_llm([("reset",)])
    error, elapsed = _timed_generate(LLMClient(api_key="test-key"))
    assert isinstance(error, LLMUnavailableError)
    _assert_within_budget(elapsed)


def test_partial_response_then_close_fails_within_budget(loopback_llm):
    loopback_llm([("partial_close",)])
    error, elapsed = _timed_generate(LLMClient(api_key="test-key"))
    assert isinstance(error, LLMUnavailableError)
    _assert_within_budget(elapsed)


def test_header_wait_is_bounded_by_budget(loopback_llm):
    """Servidor aceita, le a requisicao e nunca responde."""
    loopback_llm([("hold_headers",)])
    error, elapsed = _timed_generate(LLMClient(api_key="test-key"))
    assert isinstance(error, LLMUnavailableError)
    _assert_within_budget(elapsed)


def test_unread_connection_blocks_upload_within_budget(loopback_llm):
    """Conexao lenta no envio: o servidor aceita e nao le; o corpo estoura os buffers do SO."""
    loopback_llm([("hold_unread",)])
    huge_prompt = "x" * (32 * 1024 * 1024)
    error, elapsed = _timed_generate(LLMClient(api_key="test-key"), prompt=huge_prompt)
    assert isinstance(error, LLMUnavailableError)
    _assert_within_budget(elapsed)


def test_slow_trickle_body_is_bounded_by_budget(loopback_llm):
    loopback_llm([("trickle",)])
    error, elapsed = _timed_generate(LLMClient(api_key="test-key"))
    assert isinstance(error, LLMUnavailableError)
    _assert_within_budget(elapsed)


def test_stall_after_late_headers_is_bounded_by_budget(loopback_llm):
    """Cabecalhos chegam perto do fim do prazo e o corpo para: o prazo deve valer para o total.

    Com timeout de leitura por operacao, a leitura do corpo poderia reiniciar um novo
    intervalo completo de LLM_TIMEOUT_SECONDS apos a espera pelos cabecalhos.
    """
    loopback_llm([("delayed_headers_then_stall", BUDGET_SECONDS * 0.9)])
    error, elapsed = _timed_generate(LLMClient(api_key="test-key"))
    assert isinstance(error, LLMUnavailableError)
    _assert_within_budget(elapsed)


def test_rate_limit_then_success_respects_backoff_and_budget(loopback_llm, monkeypatch):
    loopback_llm([("status", 429), ("ok", "pronto")])
    monkeypatch.setattr(settings, "LLM_MAX_RETRIES", 1)
    monkeypatch.setattr(settings, "LLM_TIMEOUT_SECONDS", 10.0)
    started = time.monotonic()
    assert LLMClient(api_key="test-key").generate("prompt") == "pronto"
    elapsed = time.monotonic() - started
    # Backoff de 2 s antes da segunda tentativa; nao pode ser substituido por espera extra.
    assert 2.0 <= elapsed <= 2.0 + 10.0


def test_server_error_retries_stop_at_budget(loopback_llm, monkeypatch):
    loopback_llm([("status", 500)] * 6)
    monkeypatch.setattr(settings, "LLM_MAX_RETRIES", 5)
    error, elapsed = _timed_generate(LLMClient(api_key="test-key"))
    assert isinstance(error, LLMUnavailableError)
    _assert_within_budget(elapsed)
