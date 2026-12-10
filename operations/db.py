from sqlalchemy import create_engine, event, String, ForeignKey, CheckConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

class Base(DeclarativeBase):
    pass

class Asset(Base):
    __tablename__ = 'assets'
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_key: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    location: Mapped[str] = mapped_column(String(120), default='')

class WorkOrder(Base):
    __tablename__ = 'work_orders'
    __table_args__ = (CheckConstraint("status IN ('open','in_progress','done')", name='valid_status'), CheckConstraint("priority IN ('low','normal','high')", name='valid_priority'))
    id: Mapped[int] = mapped_column(primary_key=True)
    asset_id: Mapped[int] = mapped_column(ForeignKey('assets.id', ondelete='RESTRICT'), index=True)
    title: Mapped[str] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), default='open')
    priority: Mapped[str] = mapped_column(String(20), default='normal')
    notes: Mapped[str] = mapped_column(String(2000), default='')

def make_engine(url):
    options = {'connect_args': {'check_same_thread': False, 'timeout': 3}} if url.startswith('sqlite:') else {'connect_args': {'connect_timeout': 3}, 'pool_timeout': 3}
    engine = create_engine(url, pool_pre_ping=True, **options)
    if url.startswith('sqlite:'):
        @event.listens_for(engine, 'connect')
        def foreign_keys(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
    return engine
