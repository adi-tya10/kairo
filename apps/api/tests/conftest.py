import os
from collections.abc import Iterator

import pytest


@pytest.fixture(autouse=True, scope="function")
def _isolate_test_env() -> Iterator[None]:
    """Ensure local developer .env values (like DEBUG=true) never bleed into unit test defaults."""
    prev_debug = os.environ.get("DEBUG")
    os.environ["DEBUG"] = "false"
    try:
        yield
    finally:
        if prev_debug is None:
            os.environ.pop("DEBUG", None)
        else:
            os.environ["DEBUG"] = prev_debug
