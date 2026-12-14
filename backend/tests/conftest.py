import os

import pytest

TEST_DSN = os.environ.get("EXPORTOPS_TEST_DSN", "postgresql://postgres@localhost:5432/exportops_test")
os.environ["EXPORTOPS_DSN"] = TEST_DSN          # must be set before app.db is imported


@pytest.fixture
def client():
    """A freshly seeded database and an API client for each test that asks for one."""
    from fastapi.testclient import TestClient

    from app import db
    from app.main import app
    from app.seed import seed

    db.close()
    seed(TEST_DSN)
    import psycopg
    with psycopg.connect(TEST_DSN, autocommit=True) as c:     # the AI log survives seeding; tests start empty
        c.execute("TRUNCATE ai_traces")
    with TestClient(app) as c:
        yield c
    db.close()
