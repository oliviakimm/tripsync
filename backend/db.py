"""DB 연결 모듈 — PostgreSQL(psycopg) + MongoDB(PyMongo)."""
import os
from contextlib import contextmanager

import psycopg
from psycopg.rows import dict_row
from pymongo import MongoClient
from dotenv import load_dotenv

load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

PG_DSN = os.getenv("PG_DSN", "postgresql://postgres:postgres@localhost:5432/tripsync")
MONGO_URL = os.getenv("MONGO_URL", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "tripsync")

# ---------- PostgreSQL ----------
@contextmanager
def pg():
    """요청마다 커넥션을 열고, 정상 종료 시 commit / 예외 시 rollback."""
    conn = psycopg.connect(PG_DSN, row_factory=dict_row)
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_pg():
    """FastAPI Depends 용."""
    with pg() as conn:
        yield conn


# ---------- MongoDB ----------
_mongo_client = None


def mongo():
    global _mongo_client
    if _mongo_client is None:
        _mongo_client = MongoClient(MONGO_URL, serverSelectionTimeoutMS=5000)
    return _mongo_client[MONGO_DB]
