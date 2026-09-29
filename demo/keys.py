"""Single-key input without Enter/echo, so the show reacts to presenter clickers.

Clickers usually send Right/PageDown (next) and Left/PageUp (back).
"""

import asyncio
import os
import sys
import threading
from types import TracebackType

NEXT = {"enter", "space", "right", "pgdn", "down", "n"}
BACK = {"left", "pgup", "up", "b"}
QUIT = {"q"}

_SEQUENCES = {
    "\x1b[C": "right",
    "\x1b[D": "left",
    "\x1b[A": "up",
    "\x1b[B": "down",
    "\x1b[5~": "pgup",
    "\x1b[6~": "pgdn",
    "\x1b": "esc",
}


def _name(char: str) -> str:
    match char:
        case "\r" | "\n":
            return "enter"
        case " ":
            return "space"
        case "\x7f" | "\b":
            return "backspace"
        case _:
            return char


class KeyReader:
    """Reads keys in a background thread and hands them to the event loop."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[str] = asyncio.Queue()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._restore: list[object] | None = None

    def __enter__(self) -> "KeyReader":
        self._loop = asyncio.get_running_loop()
        if not sys.stdin.isatty():
            return self  # no keyboard (e.g. piped): only --auto can advance
        if os.name == "nt":
            target = self._read_windows
        else:
            import termios
            import tty

            fd = sys.stdin.fileno()
            self._restore = termios.tcgetattr(fd)
            tty.setcbreak(fd)
            target = self._read_posix
        threading.Thread(target=target, daemon=True).start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        if self._restore is not None:
            import termios

            termios.tcsetattr(sys.stdin.fileno(), termios.TCSADRAIN, self._restore)

    def _put(self, key: str) -> None:
        assert self._loop is not None
        self._loop.call_soon_threadsafe(self.queue.put_nowait, key)

    def _read_posix(self) -> None:
        import select

        fd = sys.stdin.fileno()
        while True:
            char = os.read(fd, 1).decode(errors="ignore")
            if char == "\x1b":
                while select.select([fd], [], [], 0.03)[0]:
                    char += os.read(fd, 1).decode(errors="ignore")
                self._put(_SEQUENCES.get(char, "esc"))
            else:
                self._put(_name(char))

    def _read_windows(self) -> None:
        import msvcrt

        special = {
            "M": "right",
            "K": "left",
            "H": "up",
            "P": "down",
            "I": "pgup",
            "Q": "pgdn",
        }
        while True:
            char = msvcrt.getwch()  # type: ignore[attr-defined]
            if char in ("\x00", "\xe0"):
                self._put(special.get(msvcrt.getwch(), ""))  # type: ignore[attr-defined]
            elif char == "\x1b":
                self._put("esc")
            else:
                self._put(_name(char))

    async def get(self) -> str:
        return await self.queue.get()

    def drain(self) -> None:
        while not self.queue.empty():
            self.queue.get_nowait()
