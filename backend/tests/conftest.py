import pytest

from apps.ai import services
from tests.fakes import FakeClient


@pytest.fixture(autouse=True)
def _no_ai_by_default(settings):
    """Every test starts with AI unconfigured, so developer keys never leak into the suite."""
    settings.ANTHROPIC_API_KEY = ""
    services.set_client(None)
    yield
    services.set_client(None)


@pytest.fixture
def ai_client(settings):
    """Enable AI features with a fake client; returns the fake so tests can queue responses."""
    settings.ANTHROPIC_API_KEY = "test-key"
    fake = FakeClient()
    services.set_client(fake)
    yield fake
    services.set_client(None)
