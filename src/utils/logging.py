import logging
import os
from datetime import datetime
from logging.handlers import TimedRotatingFileHandler
from typing import Optional

from src.utils.config import settings


class Logger:
    """
    Logger class to configure and provide a logger instance across the application.

    Attributes:
        _instance (Optional[Logger]): Singleton instance of the Logger class.
        logger (logging.Logger): Configured logger instance.
    """

    _instance: Optional["Logger"] = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super(Logger, cls).__new__(cls)
        return cls._instance

    def __init__(self, suffix: Optional[str] = None):
        """
        Initializes the Logger instance with a file handler and a console handler.

        Args:
            suffix (Optional[str]): Optional suffix to add to the logger name.
        """
        if not hasattr(self, "logger"):
            logger_name = "cocreate"
            if suffix:
                logger_name += f"-{suffix}"
            self.logger = logging.getLogger(logger_name)
            log_level = settings.log.level
            self.logger.setLevel(log_level)

            if settings.log.save:
                log_dir = settings.log.save_path
                os.makedirs(log_dir, exist_ok=True)
                log_file = os.path.join(
                    log_dir, f"{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
                )

                file_handler = TimedRotatingFileHandler(
                    log_file, when="midnight", interval=1
                )
                file_handler.suffix = "%Y%m%d"
                file_handler.setLevel(log_level)
                file_handler.setFormatter(self._get_formatter())
                self.logger.addHandler(file_handler)

            console_handler = logging.StreamHandler()
            console_handler.setLevel(log_level)
            console_handler.setFormatter(self._get_formatter(color=True))

            self.logger.addHandler(console_handler)

    @classmethod
    def get_logger(cls, suffix: Optional[str] = None) -> logging.Logger:
        """
        Provides the singleton logger instance with an optional suffix.

        Args:
            suffix (Optional[str]): Optional suffix to add to the logger name.

        Returns:
            logging.Logger: Configured logger instance.
        """
        return cls(suffix=suffix).logger

    def _get_formatter(self, color: bool = False) -> logging.Formatter:
        """
        Provides the log formatter. Optionally adds color to the log level names for console output.

        Args:
            color (bool): Whether to add color to the log level names. Default is False.

        Returns:
            logging.Formatter: Configured log formatter.
        """
        if color:
            return logging.Formatter(
                "\033[1;32m%(asctime)s\033[0m - \033[1;36m%(name)s\033[0m - \033[1;31m%(levelname)s\033[0m - %(message)s"
            )
        return logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")


class EndpointFilter(logging.Filter):
    """Filter class to exclude specific endpoints from log entries."""

    def __init__(
        self, excluded_endpoints: list[str], excluded_methods: list[str] = []
    ) -> None:
        """
        Initialize the EndpointFilter class.

        Args:
            excluded_endpoints: A list of endpoints to be excluded from log entries.
        """
        self.excluded_endpoints = excluded_endpoints
        self.excluded_messages = [
            "connection rejected",
            "connection closed",
            "connection open",
        ]
        self.excluded_methods = excluded_methods

    def filter(self, record: logging.LogRecord) -> bool:
        """
        Filter out log entries for excluded endpoints.

        Args:
            record: The log record to be filtered.

        Returns:
            bool: True if the log entry should be included, False otherwise.
        """
        message = record.getMessage()
        if "WebSocket" in message or any(
            excluded_message in message for excluded_message in self.excluded_messages
        ):
            return False

        if (
            record.args
            and len(record.args) >= 3
            and record.args[2] in self.excluded_endpoints
        ):
            return False

        if (
            record.args
            and len(record.args) >= 2
            and record.args[0] in self.excluded_methods
        ):
            return False

        return True


logging.getLogger("uvicorn.root").handlers = Logger().logger.handlers
logging.getLogger("uvicorn.access").handlers = Logger().logger.handlers
logging.getLogger("uvicorn.access").addFilter(
    EndpointFilter(excluded_endpoints=["/healthz"], excluded_methods=["OPTIONS"])
)
logging.getLogger("uvicorn.error").addFilter(EndpointFilter([]))
logging.getLogger("uvicorn.error").addFilter(EndpointFilter([]))
