from datetime import datetime

from app.database import Base
from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, String, Text


class GenerationJob(Base):
    __tablename__ = "generation_jobs"

    id = Column(Integer, primary_key=True, index=True)
    srs_document_id = Column(
        Integer,
        ForeignKey("srs_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    section_ids = Column(JSON, nullable=False)
    status = Column(String(20), default="pending", nullable=False)
    progress = Column(Integer, default=0, nullable=False)
    result = Column(JSON, nullable=True)
    error = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
