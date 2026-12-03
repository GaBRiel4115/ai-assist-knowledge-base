"""Logs JSON estruturados no stdout (COD-003)."""

import logging
import sys

import structlog
from structlog.types import EventDict, Processor, WrappedLogger

from app_template.core.config import Settings


def _campos_fixos(settings: Settings) -> Processor:
    def processor(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
        event_dict["service"] = settings.service_name
        event_dict["environment"] = settings.environment
        event_dict.setdefault("correlation_id", "-")
        return event_dict

    return processor


def _renomear_evento(_: WrappedLogger, __: str, event_dict: EventDict) -> EventDict:
    event_dict["message"] = event_dict.pop("event")
    return event_dict


def configure_logging(settings: Settings) -> None:
    nivel = logging.getLevelNamesMapping().get(settings.log_level.upper(), logging.INFO)
    # debug só é permitido em dev (COD-003)
    if settings.environment != "dev" and nivel < logging.INFO:
        nivel = logging.INFO

    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True, key="timestamp"),
            _campos_fixos(settings),
            structlog.processors.format_exc_info,
            _renomear_evento,
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(nivel),
        logger_factory=structlog.PrintLoggerFactory(file=sys.stdout),
        cache_logger_on_first_use=True,
    )
