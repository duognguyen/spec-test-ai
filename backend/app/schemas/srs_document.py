from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field
from typing import List, Optional

class SRSDocumentListItem(BaseModel):
    id: int
    project_id: int
    filename: str
    upload_at: datetime

    model_config = ConfigDict(from_attributes=True)

class SRSDocumentResponse(SRSDocumentListItem):
    raw_text: str

class SRSSectionResponse(BaseModel):
    id: int
    srs_document_id: int 
    parent_id: Optional[int]
    level: int
    order_index: int
    heading: str
    content: str
    char_count: int
    is_global_context: bool
    source_type: str
    content_hash: str
    test_case_count: int  = 0

    model_config=ConfigDict(from_attributes=True)

class SRSSectionListResponse(BaseModel):
    srs_document_id: int
    total_sections: int
    total_functional_sections: int
    covered_sections: int
    coverage_percent: float
    total_global_context_chars: int
    global_context_limit: int 
    sections: List[SRSSectionResponse]

class SRSSectionUpdate(BaseModel):
    is_global_context: Optional[bool] = None
    heading: Optional[str] = Field(default=None, min_length=1, max_length=500)
