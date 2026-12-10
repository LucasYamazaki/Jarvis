import logging

from jarvis_core.logging_setup import RedactFilter


def test_redacts_secrets():
    rec = logging.LogRecord(
        "x", logging.INFO, "", 0, "auth Bearer jv_abc123 key=AIzaSECRETSECRETSECRETSECRET", (), None
    )
    RedactFilter().filter(rec)
    msg = rec.getMessage()
    assert "jv_abc123" not in msg and "SECRETSECRET" not in msg
