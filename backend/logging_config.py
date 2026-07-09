"""Central logging configuration for the Automated Warehouse backend.

Call ``setup_logging()`` once at application startup.  Every module should
obtain its own logger with::

    import logging
    logger = logging.getLogger(__name__)

Log levels used across the codebase:
  DEBUG   – high-frequency detail (disabled in production)
  INFO    – lifecycle events: startup, reset, control commands, benchmark runs
  WARNING – unexpected but recoverable situations
  ERROR   – failures that need investigation
"""

from __future__ import annotations

import logging
import os


def setup_logging() -> None:
    """Configure the root logger.  Safe to call multiple times."""
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)-8s %(name)s – %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )

    # Keep uvicorn's own loggers at WARNING unless debug is requested
    if level > logging.DEBUG:
        logging.getLogger("uvicorn.access").setLevel(logging.WARNING)

    # Suppress WinError 10054 noise — Windows reports normal browser HTTP
    # connection closes as errors rather than clean shutdowns.
    logging.getLogger("asyncio").setLevel(logging.CRITICAL)
