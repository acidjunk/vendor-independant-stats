import json
from pathlib import Path

import pytest

FIXTURES = Path(__file__).parent / "fixtures"


def load(rel: str):
    return json.loads((FIXTURES / rel).read_text())


@pytest.fixture
def fixture():
    return load
