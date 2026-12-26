import logging
import os
import time
from collections.abc import Generator
from contextlib import contextmanager
from typing import Final

from opentelemetry import metrics, trace
from opentelemetry.exporter.otlp.proto.http.log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.logging.handler import LoggingHandler
from opentelemetry.sdk.logs import LoggerProvider
from opentelemetry.sdk.logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from bot.logs import LOG_DETAILS, add_details

# These do nothing until configure_telemetry() is called
TRACER: Final = trace.get_tracer("bot")
METER: Final = metrics.get_meter("bot")
DURATION: Final = METER.create_histogram(
    "bot.handler.duration",
    unit="s",
    description="How long commands and events take",
    explicit_bucket_boundaries_advisory=[0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30],
)
FAILURES: Final = METER.create_counter(
    "bot.handler.failures", description="Unexpected errors in commands and events"
)


def configure_telemetry() -> None:
    """Send logs, traces and metrics to wherever the OTEL_* variables say.

    Everything is sent from other threads, and the rest is sent when Python exits.
    """
    os.environ.setdefault("OTEL_SERVICE_NAME", "suggestions-stoat")
    logging.getLogger("opentelemetry.util.re").addFilter(hide_header)

    tracer_provider = TracerProvider()
    tracer_provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    trace.set_tracer_provider(tracer_provider)

    reader = PeriodicExportingMetricReader(OTLPMetricExporter())
    metrics.set_meter_provider(MeterProvider([reader]))

    logger_provider = LoggerProvider()
    logger_provider.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter()))
    handler = LoggingHandler(logger_provider=logger_provider)
    handler.addFilter(add_details)
    logging.getLogger().addHandler(handler)


def hide_header(record: logging.LogRecord) -> bool:
    """OpenTelemetry logs the whole of a mistyped header, which could hold a key."""
    record.msg = "Ignored an OpenTelemetry header that isn't in the form name=value"
    record.args = ()
    return True


@contextmanager
def track(name: str, **ids: str) -> Generator[None]:
    """Record a command or event, and add its name and IDs to everything it logs.

    Only pass IDs, never names or what people wrote.
    """
    started = time.perf_counter()
    details = {"handler": name, **ids}
    token = LOG_DETAILS.set(details)
    # An error's message could hold what someone wrote, so spans don't get it
    with TRACER.start_as_current_span(
        name,
        attributes=ids,
        record_exception=False,
        set_status_on_exception=False,
        end_on_exit=False,
    ) as span:
        try:
            yield

        except Exception as error:
            record_failure(error)
            raise

        finally:
            if details:
                # A span that never ends is never sent
                span.end()
                DURATION.record(
                    time.perf_counter() - started, {"handler": details["handler"]}
                )

            LOG_DETAILS.reset(token)


def rename(name: str) -> None:
    """Use a subcommand's own name, once stoat.py has worked out which one it is."""
    trace.get_current_span().update_name(name)
    details = LOG_DETAILS.get()
    if details is not None:
        details["handler"] = name


def add_ids(**ids: str) -> None:
    """Add IDs, or which way a vote went, once a command or event knows them."""
    trace.get_current_span().set_attributes(ids)
    details = LOG_DETAILS.get()
    if details is not None:
        details.update(ids)


def stop_tracking() -> None:
    """Record nothing about this event, as it has nothing to do with the bot."""
    details = LOG_DETAILS.get()
    if details is not None:
        details.clear()


def record_failure(error: BaseException) -> None:
    """Mark the command or event being tracked as failed."""
    trace.get_current_span().set_status(trace.StatusCode.ERROR, type(error).__name__)
    details = LOG_DETAILS.get() or {}
    FAILURES.add(1, {"handler": details.get("handler", "")})
