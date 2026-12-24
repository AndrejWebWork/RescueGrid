import pytest

from app.ingestion.scenarios import build_toy_scenario
from app.ingestion.toy import build_toy_network
from app.repositories.sql_store import save_network, save_scenario


def test_sqlite_roundtrip(tmp_path):
    url = f"sqlite:///{tmp_path}/rescue.db"
    save_network(url, build_toy_network())
    scenario = build_toy_scenario("S00", seed=1)
    save_scenario(url, scenario)
    from sqlalchemy import create_engine, text

    with create_engine(url).connect() as connection:
        edges = connection.execute(text("SELECT COUNT(*) FROM road_edges")).scalar()
        nodes = connection.execute(text("SELECT COUNT(*) FROM nodes")).scalar()
        groups = connection.execute(text("SELECT COUNT(*) FROM demand_groups")).scalar()
        shelters = connection.execute(text("SELECT COUNT(*) FROM shelters")).scalar()
    assert edges == 5
    assert nodes == 6
    assert groups == 3
    assert shelters == 2
    with pytest.raises(ValueError):
        changed = scenario.model_copy(deep=True)
        changed.content_hash = "0" * 64
        save_scenario(url, changed)
