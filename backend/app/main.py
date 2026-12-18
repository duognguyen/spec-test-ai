from fastapi import FastAPI, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.database import init_pgvector, get_db, engine, Base
from app import models
from app.routers import project_router, srs_router, test_case_router


app = FastAPI(title="AI-Driven QA & Test Management API")

@app.on_event("startup")
def on_startup():
    init_pgvector()
    # Tự động tạo các bảng trong PostgreSQL nếu chưa tồn tại
    Base.metadata.create_all(bind=engine)


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
    # Kiểm tra kết nối DB và xem extension vector đã bật chưa
    result = db.execute(
        text("SELECT extname FROM pg_extension WHERE extname = 'vector';")
    ).fetchone()
    return {
        "status": "ok",
        "database": "connected",
        "pgvector_enabled": result is not None,
    }

app.include_router(project_router.router)
app.include_router(srs_router.router)
app.include_router(test_case_router.router)