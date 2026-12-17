import os
from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()   

def init_pgvector():
    """Tự động kích hoạt extension pgvector trong PostgreSQL nếu chưa có."""
    with engine.connect() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector;"))
        conn.commit()

def get_db():
    """Dependency cung cấp phiên làm việc (session) DB cho mỗi API request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()