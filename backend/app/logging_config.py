"""
Structured logging setup.

Audit finding addressed: "No structured logging (requests are only visible
as raw Uvicorn access logs)."

Uses a JSON-ish key=value formatter (no new dependency) so log lines are
greppable/parseable by log aggregators without pulling in a JSON logging
library under a tight deadline. Swap the formatter for python-json-logger
later if a log aggregator requires strict JSON.
"""
import logging
import sys


class KeyValueFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        base = (
            f'time="{self.formatTime(record)}" '
            f'level={record.levelname} '
            f'logger={record.name} '
            f'msg="{record.getMessage()}"'
        )
        extras = {
            k: v for k, v in record.__dict__.items()
            if k not in logging.LogRecord("", 0, "", 0, "", (), None).__dict__
            and k not in ("message", "asctime")
        }
        for key, value in extras.items():
            base += f" {key}={value}"
        return base


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(KeyValueFormatter())

    root = logging.getLogger("casalonga")
    root.setLevel(level)
    root.addHandler(handler)
    root.propagate = False
