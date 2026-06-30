import json
import logging
from rag.logging_config import JsonFormatter, log_event


def test_json_formatter_emits_valid_json_with_fields():
    record = logging.LogRecord("rag.test", logging.INFO, "f", 1, "hello", None, None)
    record.extra_fields = {"question": "q", "refused": True}
    out = JsonFormatter().format(record)
    parsed = json.loads(out)
    assert parsed["level"] == "INFO"
    assert parsed["message"] == "hello"
    assert parsed["question"] == "q"
    assert parsed["refused"] is True


def test_log_event_attaches_fields(caplog):
    logger = logging.getLogger("rag.test.event")
    with caplog.at_level(logging.INFO):
        log_event(logger, "query_handled", n_sources=3)
    rec = next(r for r in caplog.records if r.message == "query_handled")
    assert rec.extra_fields["n_sources"] == 3
