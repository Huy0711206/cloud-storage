"""Classify by fixtures so PostgreSQL cases in mixed files cannot fall through."""
import pytest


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
