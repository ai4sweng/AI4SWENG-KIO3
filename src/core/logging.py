import logging
import sys

from loguru import logger

__all__ = ["setup_logging"]


def _disable_default_logging() -> None:
    for name in logging.root.manager.loggerDict:
        log = logging.getLogger(name)
        log.handlers = []  # replace default handlers
        log.propagate = False  # don't bubble up to root logger


def setup_logging(log_level: str) -> None:
    logger.remove()

    logger.add(
        sys.stdout,
        level=log_level,
        colorize=True,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{line}</cyan> - "
            "<level>{message}</level>"
        ),
    )

    _disable_default_logging()
