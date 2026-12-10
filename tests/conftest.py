"""Optional real PostgreSQL matrix; isolated schema per case, never truncate shared data."""
import os
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url


@pytest.fixture
def isolated_database(tmp_path):
    base = os.getenv('TEST_DATABASE_URL')
    engines = []
    schemas = []
    if base:
        url = make_url(base)
        if (url.drivername, url.host, url.port, url.database, url.username) != (
            'postgresql+psycopg', '127.0.0.1', 5433, 'portfolio_test', 'portfolio_user'
        ):
            pytest.fail('TEST_DATABASE_URL must target the dedicated local portfolio_test instance', pytrace=False)
        admin = create_engine(base, connect_args={'connect_timeout': 5})
        engines.append(admin)
    else:
        admin = None

    def fresh_url():
        if admin is None:
            return 'sqlite:///' + (tmp_path / f'{uuid.uuid4().hex}.db').as_posix()
        schema = 'qa_' + uuid.uuid4().hex
        with admin.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        schemas.append(schema)
        return make_url(base).update_query_dict({'options': f'-csearch_path={schema}'}).render_as_string(hide_password=False)

    try:
        yield fresh_url
    finally:
        if admin is not None:
            try:
                for schema in schemas:
                    with admin.begin() as connection:
                        connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            finally:
                for engine in engines:
                    engine.dispose()


@pytest.fixture
def database_url(isolated_database):
    return isolated_database()
