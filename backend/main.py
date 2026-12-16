"""TripSync — FastAPI 진입점.

실행:  uvicorn main:app --reload      (backend 폴더에서)
API 문서: http://localhost:8000/docs
화면:     http://localhost:8000/
"""
import os

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from auth import CurrentUser
from db import get_pg, mongo
from deps import to_float
from rates import refresh_if_stale
from routers import auth_routes, expenses, itinerary, settlements, trips

app = FastAPI(
    title="TripSync API",
    description="Collaborative Travel & Financial Management — PostgreSQL + MongoDB + FastAPI",
    version="1.0.0",
)

# UI를 다른 주소로 배포하는 경우를 위해 CORS 허용
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

for r in (auth_routes, trips, expenses, itinerary, settlements):
    app.include_router(r.router)


@app.get("/api/health", tags=["meta"])
def health(conn=Depends(get_pg)):
    pg_ver = conn.execute("SELECT version() AS v").fetchone()["v"].split(",")[0]
    mongo().command("ping")
    return {"postgres": pg_ver, "mongodb": "ok"}


@app.get("/api/categories", tags=["meta"])
def categories(conn=Depends(get_pg)):
    return conn.execute("SELECT * FROM categories ORDER BY category_id").fetchall()


@app.get("/api/exchange-rates", tags=["meta"])
def exchange_rates(refresh: bool = False, conn=Depends(get_pg)):
    """환율 목록. 오래됐으면 실시간 환율로 먼저 갱신한다 (refresh=true 면 강제 갱신 시도)."""
    refresh_if_stale(conn, force=refresh)
    return [to_float(r) for r in conn.execute("SELECT * FROM exchange_rates ORDER BY currency").fetchall()]


# 프론트엔드 정적 파일 (API 라우트 뒤에 마운트)
FRONTEND = os.path.join(os.path.dirname(__file__), "..", "frontend")
if os.path.isdir(FRONTEND):
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
