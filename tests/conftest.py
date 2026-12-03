import pytest

from ap_agent.agent import OfflineAgent
from ap_agent.data_gen import build_dataset
from ap_agent.engine import Engine
from ap_agent.tools import APTools


@pytest.fixture(scope="session")
def data():
    return build_dataset()


@pytest.fixture(scope="session")
def engine(data):
    return Engine(data)


@pytest.fixture(scope="session")
def rows(engine):
    return engine.run()


@pytest.fixture(scope="session")
def by_id(rows):
    return {r["item_id"]: r for r in rows}


@pytest.fixture(scope="session")
def flagged(rows):
    """Code -> list of flagged rows carrying that finding."""
    out = {}
    for r in rows:
        for f in r["findings"]:
            out.setdefault(f["code"], []).append(r)
    return out


@pytest.fixture(scope="session")
def triage(data, engine):
    agent = OfflineAgent(APTools(data, engine))
    cache = {}

    def _triage(row):
        if row["item_id"] not in cache:
            cache[row["item_id"]] = agent.triage(row)
        return cache[row["item_id"]]
    return _triage
