import pytest

from crosscheck.config import load_settings


@pytest.fixture
def settings():
    return load_settings()
