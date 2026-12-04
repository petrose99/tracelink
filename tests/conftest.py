import pytest


@pytest.fixture(autouse=True)
def _models_not_resting():
    """A model that failed in one test must not be skipped in the next (agent/brief.py RESTING, step 4zm)."""
    from agent import brief as B
    B.RESTING.clear()
    yield
    B.RESTING.clear()
