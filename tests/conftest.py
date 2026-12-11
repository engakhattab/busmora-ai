import asyncio
import os
import sys
from collections.abc import Callable, Mapping

import pytest

os.environ.setdefault("LITELLM_LOCAL_MODEL_COST_MAP", "true")

if sys.platform == "win32":
    # Defined only on Windows: pytest-asyncio requires a non-empty mapping whenever the
    # hook exists, and other platforms should keep the default loop.

    def pytest_asyncio_loop_factories(
        config: pytest.Config,
        item: pytest.Item,
    ) -> Mapping[str, Callable[[], asyncio.AbstractEventLoop]]:
        """Match bootstrap.event_loop: psycopg's async driver needs the selector loop."""
        return {"selector": asyncio.SelectorEventLoop}
