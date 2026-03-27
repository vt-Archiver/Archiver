from __future__ import annotations

import logging


DEFAULT_LOG_FORMAT = "%(asctime)s [%(levelname)s] %(name)s - %(message)s"
DEFAULT_DATE_FORMAT = "%Y-%m-%d %H:%M:%S"


def configure_logging(level: int = logging.INFO) -> None:
    root_logger = logging.getLogger()
    if not root_logger.handlers:
        logging.basicConfig(
            level=level,
            format=DEFAULT_LOG_FORMAT,
            datefmt=DEFAULT_DATE_FORMAT,
        )
    else:
        root_logger.setLevel(level)


def get_logger(name: str, level: int | None = None) -> logging.Logger:
    if level is None:
        configure_logging()
    else:
        configure_logging(level=level)
    return logging.getLogger(name)
