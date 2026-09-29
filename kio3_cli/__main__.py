"""kio3: start KIO3 and talk to its agent from the terminal.

uv run kio3                     start PostgreSQL, KIO3, and open the prompt
uv run kio3 --url URL           use a KIO3 that is already running (DEMO_TRACE=true)
uv run kio3 --replay [FILE]     replay a recorded session, offline
"""

import argparse
import asyncio
import atexit
import sys
from pathlib import Path

from rich.console import Console
from rich.text import Text

from kio3_cli import views
from kio3_cli.backend import Backend, Kio3Error, LiveBackend, Recorder, ReplayBackend
from kio3_cli.paths import (
    HISTORY_FILE,
    RECORDINGS_DIR,
    ROOT,
    SERVER_LOG,
    new_recording_path,
)
from kio3_cli.repl import Repl
from kio3_cli.server import (
    Server,
    ensure_database,
    read_config,
    run_migrations,
    start_server,
)


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="kio3",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--url", help="use a KIO3 that is already running at URL")
    parser.add_argument("--port", type=int, help="port for the KIO3 started by kio3")
    parser.add_argument(
        "--replay",
        nargs="?",
        const="latest",
        metavar="FILE",
        help="replay a recorded session (default: the most recent one)",
    )
    parser.add_argument("--speed", type=float, default=1.0, help="replay speed factor")
    parser.add_argument(
        "--no-record", action="store_true", help="do not record this session"
    )
    return parser.parse_args(argv)


def _relative(path: Path) -> Path:
    try:
        return path.resolve().relative_to(Path.cwd())
    except ValueError:
        return path


def _enable_history() -> None:
    try:
        import readline
    except ImportError:  # e.g. Windows without pyreadline
        return
    HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        readline.read_history_file(HISTORY_FILE)
    except OSError:
        pass
    atexit.register(readline.write_history_file, HISTORY_FILE)


def _replay_file(choice: str) -> Path:
    if choice != "latest":
        return Path(choice).expanduser()
    recordings = sorted(RECORDINGS_DIR.glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    if not recordings:
        raise Kio3Error(f"no recorded sessions in {_relative(RECORDINGS_DIR)}")
    return recordings[-1]


def _check(console: Console, label: str, detail: str) -> None:
    console.print(
        Text("  ✓ ", style=views.OK)
        + Text(label.ljust(16), style="bold")
        + Text(detail, style=views.MUTED)
    )


def run(args: argparse.Namespace, console: Console) -> int:
    server: Server | None = None
    backend: Backend | None = None
    recorder: Recorder | None = None

    console.print(Text("KIO3 · agentic requirements engineering", style=views.ACCENT))
    with asyncio.Runner() as runner:
        try:
            if args.replay:
                path = _replay_file(args.replay)
                replay = ReplayBackend(path, args.speed)
                backend = replay
                _check(
                    console, "replay", f"{_relative(path)} (offline: no KIO3, no LLM)"
                )
                repl = Repl(console, backend, runner, replay.steps())
            else:
                url = args.url
                if not url:
                    with console.status("reading the configuration…"):
                        config = read_config()
                    _check(console, "configuration", str(_relative(ROOT / ".env")))
                    with console.status("starting PostgreSQL…"):
                        where = ensure_database(config)
                    _check(console, "PostgreSQL", where)
                    with console.status("applying the database migrations…"):
                        run_migrations()
                    _check(console, "migrations", "up to date")
                    with console.status("starting KIO3…"):
                        server = start_server(args.port)
                    url = server.url
                    _check(
                        console, "KIO3 service", f"{url} · log {_relative(SERVER_LOG)}"
                    )
                recorder = None if args.no_record else Recorder(new_recording_path())
                backend = LiveBackend(url, recorder)
                repl = Repl(console, backend, runner)

            with console.status("connecting to the agent…"):
                runner.run(repl.connect())
            repl.welcome()
            repl.print_inputs()
            _enable_history()
            repl.loop()
        except Kio3Error as exc:
            console.print(Text(f"  ✗ {exc}", style=views.BAD))
            return 1
        finally:
            if backend is not None:
                runner.run(backend.close())
            if server is not None:
                with console.status("stopping KIO3…"):
                    server.stop()

    if recorder is not None and recorder.written:
        console.print(
            Text(
                f"Session recorded in {_relative(recorder.path)} · "
                "replay it offline with: uv run kio3 --replay",
                style=views.MUTED,
            )
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    console = Console()
    try:
        return run(parse_args(argv), console)
    except KeyboardInterrupt:
        console.print()
        return 130


if __name__ == "__main__":
    sys.exit(main())
