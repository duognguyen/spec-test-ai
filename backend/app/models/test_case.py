from datetime import datetime
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey, JSON
from app.database import Base

class TestCase(Base):
    __tablename__="test_case"

    id = Column(Integer, primary_key=True, index=True)
    project_id = Column(Integer, ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    srs_document_id = Column(Integer, ForeignKey("srs_documents.id", ondelete="CASCADE"), nullable=False)
    srs_section_id = Column(Integer, ForeignKey("srs_sections.id", ondelete="SET NULL"), nullable=True, index=True)
    code = Column(String(50), nullable=False)               
    module = Column(String(150), nullable=False)            
    title = Column(String(300), nullable=False)
    test_type = Column(String(50), nullable=False)          
    preconditions = Column(Text, nullable=True)
    test_data = Column(Text, nullable=True)
    steps = Column(JSON, nullable=False)                    
    expected_result = Column(Text, nullable=False)
    priority = Column(String(30), default="Medium")         
    status = Column(String(30), default="Draft")            
    created_at = Column(DateTime, default=datetime.utcnow)