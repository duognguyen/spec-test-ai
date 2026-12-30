from datetime import datetime

from app.database import Base
from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import relationship


class SRSDocument(Base):
    __tablename__ = "srs_documents"

    id = Column(Integer, primary_key=True)
    project_id = Column(
        Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False
    )
    filename = Column(String(255), nullable=False)
    raw_text = Column(Text, nullable=False)
    upload_at = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project", back_populates="srs_documents")
