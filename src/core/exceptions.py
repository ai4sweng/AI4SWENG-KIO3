class BaseException(Exception):
    """Base exception for all exceptions in the application."""

    status_code: int = 0
    message: str = ""

    def __init__(self, status_code: int, message: str) -> None:
        self.status_code = status_code
        self.message = message
