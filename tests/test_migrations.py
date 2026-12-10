"""Acceptance verification of existing migrations, empty and populated databases."""
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text

def test_empty_and_populated_upgrade(database_url, monkeypatch):
    url = database_url
    monkeypatch.setenv('DATABASE_URL', url)
    cfg = Config('alembic.ini')
    command.upgrade(cfg, '001')
    engine = create_engine(url)
    with engine.begin() as c:
        c.execute(text("INSERT INTO assets(asset_key,name,location) VALUES ('KEEP-1','Retained pump','Plant A')"))
    command.upgrade(cfg, 'head')
    command.upgrade(cfg, 'head')
    with engine.connect() as c:
        assert c.execute(text('SELECT asset_key,name,location FROM assets')).all() == [('KEEP-1','Retained pump','Plant A')]
        assert c.execute(text('SELECT count(*) FROM work_orders')).scalar_one() == 0
        assert c.execute(text('SELECT version_num FROM alembic_version')).scalar_one() == '002'
    engine.dispose()
