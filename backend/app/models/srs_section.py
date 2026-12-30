from app.database import Base
from sqlalchemy import (
    Boolean,
    Column,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
)


class SRSSection(Base):
    __tablename__ = "srs_sections"
    __table_args__ = (
        UniqueConstraint("srs_document_id", "order_index", name="uq_srs_section_order"),
    )

    id = Column(Integer, primary_key=True, index=True)
    srs_document_id = Column(
        Integer,
        ForeignKey("srs_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    parent_id = Column(
        Integer, ForeignKey("srs_sections.id", ondelete="SET NULL"), nullable=True
    )
    level = Column(SmallInteger, default=0, nullable=False)
    order_index = Column(Integer, nullable=False)
    heading = Column(String(500), nullable=False)
    content = Column(Text, nullable=False)
    char_count = Column(Integer, nullable=False)
    is_global_context = Column(Boolean, default=False, nullable=False)
    source_type = Column(String(20), nullable=False)
    content_hash = Column(String(64), nullable=False)
