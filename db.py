"""
Database layer (SQLAlchemy) — SQLite now, MySQL later with no code changes.

By default the app uses a local SQLite file (attendance.db). To switch to MySQL,
just set environment variables before starting the server — the same models are
used and the tables are created automatically:

    set DB_BACKEND=mysql
    set DB_HOST=127.0.0.1
    set DB_PORT=3306
    set DB_NAME=attendance
    set DB_USER=root
    set DB_PASSWORD=your-db-password

(MySQL also needs the driver:  pip install pymysql)

Nothing else changes — call init_db() on startup and the tables are generated.
"""

import os
from sqlalchemy import (
    create_engine, Column, Integer, String, UniqueConstraint, inspect, text,
)
from sqlalchemy.orm import declarative_base, sessionmaker

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def _build_url():
    backend = os.environ.get("DB_BACKEND", "sqlite").lower()
    if backend == "mysql":
        user = os.environ.get("DB_USER", "root")
        password = os.environ.get("DB_PASSWORD", "")
        host = os.environ.get("DB_HOST", "127.0.0.1")
        port = os.environ.get("DB_PORT", "3306")
        name = os.environ.get("DB_NAME", "attendance")
        return f"mysql+pymysql://{user}:{password}@{host}:{port}/{name}"
    # default: SQLite file alongside the app
    path = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "attendance.db"))
    return f"sqlite:///{path}"


DB_URL = _build_url()
DB_BACKEND = "mysql" if DB_URL.startswith("mysql") else "sqlite"

# SQLite + Flask's threaded server needs this flag; harmless to omit for MySQL.
_connect_args = {"check_same_thread": False} if DB_BACKEND == "sqlite" else {}
engine = create_engine(DB_URL, connect_args=_connect_args, pool_pre_ping=True, future=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False, future=True)
Base = declarative_base()


class User(Base):
    __tablename__ = "users"
    username = Column(String(150), primary_key=True)   # stored lower-cased
    password = Column(String(255), nullable=False)      # salted hash
    role = Column(String(20), nullable=False, default="student")
    name = Column(String(150), nullable=False)
    email = Column(String(255))
    phone = Column(String(50))
    # 1 => user must change their password before using the app (admin-assigned)
    must_change = Column(Integer, default=0)


class Attendance(Base):
    __tablename__ = "attendance"
    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(150), nullable=False, index=True)
    date = Column(String(10), nullable=False, index=True)   # YYYY-MM-DD (sorts lexically)
    time = Column(String(8), nullable=False)                # HH:MM:SS
    status = Column(String(20), nullable=False, default="On-time")  # On-time | Late
    note = Column(String(255))      # reason text for manual corrections
    source = Column(String(20), default="camera")           # camera | manual
    __table_args__ = (UniqueConstraint("name", "date", name="uq_attendance_name_date"),)


def _ensure_columns():
    """Additively add any columns missing from pre-existing tables (simple migration).

    create_all() never alters existing tables, so when we add a model column we
    ALTER TABLE ... ADD COLUMN here. ADD COLUMN is standard on SQLite and MySQL.
    """
    insp = inspect(engine)
    for table in Base.metadata.sorted_tables:
        if not insp.has_table(table.name):
            continue
        existing = {c["name"] for c in insp.get_columns(table.name)}
        for col in table.columns:
            if col.name in existing:
                continue
            coltype = col.type.compile(engine.dialect)
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table.name} ADD COLUMN {col.name} {coltype}"))
            print(f"✅ DB migration: added column {table.name}.{col.name}")


def init_db():
    """Create tables if missing, then add any newly-introduced columns."""
    Base.metadata.create_all(engine)
    _ensure_columns()


def session():
    """Return a new Session (use as a context manager: `with db.session() as s:`)."""
    return SessionLocal()
