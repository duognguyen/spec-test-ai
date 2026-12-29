from contextlib import asynccontextmanager
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text
from sqlalchemy.orm import Session
from app.database import init_pgvector, get_db, engine, Base
from app import models
from app.routers import project_router, srs_router, test_case_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_pgvector()
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="AI-Driven QA & Test Management API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check(db: Session = Depends(get_db)):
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