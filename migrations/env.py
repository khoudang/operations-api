import os
from alembic import context
from sqlalchemy import create_engine
url = os.getenv('DATABASE_URL', 'sqlite:///operations.db')
if context.is_offline_mode():
    context.configure(url=url, literal_binds=True)
    with context.begin_transaction(): context.run_migrations()
else:
    engine = create_engine(url)
    with engine.connect() as connection:
        if url.startswith('sqlite:'):
            connection.exec_driver_sql('PRAGMA foreign_keys=ON')
            connection.commit()
        context.configure(connection=connection)
        with context.begin_transaction(): context.run_migrations()
    engine.dispose()
