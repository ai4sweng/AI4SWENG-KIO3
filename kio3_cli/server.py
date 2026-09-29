"""Starts what KIO3 needs: PostgreSQL (in Docker), the migrations, the service."""

import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import httpx
from pydantic import ValidationError

from kio3_cli.backend import Kio3Error
from kio3_cli.paths import ROOT, SERVER_LOG

if TYPE_CHECKING:
    from src.core.config import Config

COMPOSE_FILE = ROOT / "docker" / "docker-compose.yml"


def read_config() -> "Config":
    """The service configuration, from the repository's .env."""
    from src.core.config import Config

    env_file = ROOT / ".env"
    try:
        config = Config(_env_file=env_file)  # type: ignore[call-arg]
    except ValidationError as exc:
        missing = sorted({str(error["loc"][0]) for error in exc.errors()})
        hint = (
            f"{env_file} is missing: copy .env.template to .env and fill it in"
            if not env_file.exists()
            else f"set {', '.join(missing)} in {env_file}"
        )
        raise Kio3Error(f"KIO3 is not configured: {hint}")
    if config.OPENAI_API_KEY in ("", "openai-api-key"):
        raise Kio3Error(f"set a real OPENAI_API_KEY in {env_file}")
    return config


def port_open(host: str, port: int, timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def ensure_database(config: "Config") -> str:
    """Make PostgreSQL reachable; returns how it was done."""
    host, port = config.DATABASE_ADDRESS, config.DATABASE_PORT
    if port_open(host, port):
        return f"{host}:{port}"
    if host not in ("localhost", "127.0.0.1"):
        raise Kio3Error(f"PostgreSQL is not reachable at {host}:{port}")
    if shutil.which("docker") is None:
        raise Kio3Error(
            f"PostgreSQL is not reachable at {host}:{port} and Docker is not installed"
        )

    result = subprocess.run(
        [
            "docker",
            "compose",
            "-f",
            str(COMPOSE_FILE),
            "up",
            "-d",
            "--wait",
            "postgres-db",
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=300,
    )
    if result.returncode != 0:
        output = result.stderr or result.stdout
        if "Cannot connect to the Docker daemon" in output:
            raise Kio3Error("Docker is not running: start Docker Desktop and retry")
        raise Kio3Error(f"could not start PostgreSQL with Docker:\n{_tail(output)}")

    for _ in range(60):
        if port_open(host, port):
            return f"{host}:{port} (started with Docker)"
        time.sleep(0.5)
    raise Kio3Error(f"PostgreSQL did not become reachable at {host}:{port}")


def run_migrations() -> None:
    alembic = shutil.which("alembic", path=str(Path(sys.executable).parent))
    command = (
        [alembic, "upgrade", "head"]
        if alembic
        else [sys.executable, "-m", "alembic", "upgrade", "head"]
    )
    result = subprocess.run(
        command, cwd=ROOT, capture_output=True, text=True, timeout=300
    )
    if result.returncode != 0:
        raise Kio3Error(f"database migrations failed:\n{_tail(result.stderr)}")


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@dataclass
class Server:
    process: subprocess.Popen[bytes]
    url: str

    def stop(self) -> None:
        if self.process.poll() is not None:
            return
        if os.name == "nt":
            self.process.terminate()
        else:
            self.process.send_signal(signal.SIGINT)  # uvicorn's graceful shutdown
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()


def start_server(port: int | None) -> Server:
    """Run the KIO3 service (with tracing on) in a child process."""
    port = port or free_port()
    url = f"http://127.0.0.1:{port}"
    SERVER_LOG.parent.mkdir(parents=True, exist_ok=True)
    log = SERVER_LOG.open("wb")
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "main:app",
            "--host",
            "127.0.0.1",
            "--port",
            str(port),
        ],
        cwd=ROOT,
        stdout=log,
        stderr=subprocess.STDOUT,
        env={**os.environ, "DEMO_TRACE": "true", "PYTHONUNBUFFERED": "1"},
    )
    server = Server(process, url)

    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise Kio3Error(
                f"KIO3 stopped while starting ({SERVER_LOG}):\n"
                f"{_tail(SERVER_LOG.read_text(errors='replace'))}"
            )
        try:
            if httpx.get(f"{url}/health/", timeout=1).status_code == 200:
                return server
        except httpx.TransportError:
            pass
        time.sleep(0.25)
    server.stop()
    raise Kio3Error(f"KIO3 did not start within a minute; see {SERVER_LOG}")


def _tail(text: str, lines: int = 12) -> str:
    return "\n".join(text.strip().splitlines()[-lines:])
