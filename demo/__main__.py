"""KIO3 demo: example requests to POST /agent/, live, with the internals on screen.

uv run python -m demo                   # live (needs KIO3 with DEMO_TRACE=true)
uv run python -m demo --replay          # offline, replays demo/fallback.jsonl
"""

import argparse
import asyncio
import sys
from pathlib import Path

from rich.console import Console

from demo.backend import LiveBackend, Recorder, ReplayBackend, new_recording_path
from demo.keys import KeyReader
from demo.examples import DEFAULT_EXAMPLES, load_examples
from demo.show import Show

FALLBACK = Path(__file__).parent / "fallback.jsonl"


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m demo",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--base-url", default="http://localhost:8000", help="KIO3 address (live mode)"
    )
    parser.add_argument(
        "--replay",
        nargs="?",
        const=FALLBACK,
        type=Path,
        metavar="RECORDING",
        help=f"replay a recorded show instead of calling KIO3 (default: {FALLBACK.name})",
    )
    parser.add_argument(
        "--speed",
        type=float,
        default=1.0,
        help="replay speed factor, e.g. 2 for twice as fast",
    )
    parser.add_argument(
        "--auto",
        type=float,
        metavar="SECONDS",
        help="advance automatically after SECONDS per slide",
    )
    parser.add_argument(
        "--no-audience", action="store_true", help="skip the 'ask the planner' slide"
    )
    parser.add_argument(
        "--no-record", action="store_true", help="do not record the live show"
    )
    parser.add_argument(
        "--examples",
        type=Path,
        default=DEFAULT_EXAMPLES,
        help="the example requests to show (TOML)",
    )
    return parser.parse_args()


def _relative(path: Path) -> Path:
    try:
        return path.resolve().relative_to(Path.cwd())
    except ValueError:
        return path


async def main(args: argparse.Namespace) -> int:
    console = Console()
    showcase = load_examples(args.examples)

    if args.replay:
        if not args.replay.exists():
            console.print(
                f"[red]No recording at {args.replay}.[/] Record one with a live run first."
            )
            return 1
        backend = ReplayBackend(args.replay, args.speed)
    else:
        recorder = None if args.no_record else Recorder(new_recording_path())
        backend = LiveBackend(args.base_url, recorder)

    try:
        with KeyReader() as keys:
            show = Show(
                console,
                backend,
                showcase,
                keys,
                auto=args.auto,
                audience=not args.no_audience,
            )
            if not await show.preflight():
                return 1
            await show.play()
    finally:
        await backend.close()

    if (
        isinstance(backend, LiveBackend)
        and backend.recorder
        and backend.recorder.written
    ):
        saved = _relative(backend.recorder.path)
        console.print(f"Recording saved to [bold]{saved}[/]")
        console.print(
            f"Keep it as the offline fallback with:  cp {saved} {_relative(FALLBACK)}"
        )
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main(parse_args())))
    except KeyboardInterrupt:
        sys.exit(130)
