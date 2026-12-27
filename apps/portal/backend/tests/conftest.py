"""Classify by fixtures so PostgreSQL cases in mixed files cannot fall through."""
import pytest


@pytest.fixture
def sandbox_head(monkeypatch):
    """Isolate the Sandbox preflight for checkout and its shared business fixture."""
    from unittest.mock import Mock
    from app.features.payments import sandbox

    sandbox._rejected.cache_clear()
    monkeypatch.setattr(sandbox, "monotonic", lambda: 60)
    connection = Mock()
    response = connection.return_value.getresponse.return_value
    response.status = 302
    response.getheader.return_value = "/paymentv2/Payment/SelectMethod.html"
    monkeypatch.setattr(sandbox, "HTTPSConnection", connection)
    yield connection
    sandbox._rejected.cache_clear()


def pytest_collection_modifyitems(items):
    for item in items:
        name = item.path.name
        if "pg" in item.fixturenames:
            item.add_marker(pytest.mark.postgres)
            item.add_marker(pytest.mark.integration)
        if name.startswith(("test_s3", "test_storage", "test_plan", "test_upload", "test_multipart")):
            item.add_marker(pytest.mark.storage)
        if name in {"test_origin_guard.py", "test_otp.py", "test_admin_operations.py"}:
            item.add_marker(pytest.mark.security)
        if name in {"test_frontend.py"}:
            item.add_marker(pytest.mark.unit)
        if name.startswith("test_s3"):
            item.add_marker(pytest.mark.integration)
