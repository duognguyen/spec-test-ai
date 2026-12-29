from datetime import datetime
from typing import Any, List, Optional
from pydantic import BaseModel, ConfigDict, Field

class GeneratedTestcaseItem(BaseModel):
    module: str
    title: str
    test_type: str
    preconditions: str
    test_data: str
    steps: List[str]
    expected_result: str
    priority: str

class GeneratedTestcaseList(BaseModel):
    test_case: List[GeneratedTestcaseItem]

class GenerateTestcaseRequest(BaseModel):
    # Danh sách ID các section muốn sinh. Nếu bỏ trống -> tự chọn toàn bộ mục chức năng (is_global_context=False)
    section_ids: Optional[List[int]] = None
    max_cases_per_section: int = Field(default=6, ge=1, le=20)

class TestcaseUpdate(BaseModel):
    module: Optional[str] = Field(default=None, min_length=1, max_length=150)
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    test_type: Optional[str] = Field(default=None, min_length=1, max_length=50)
    preconditions: Optional[str] = None
    test_data: Optional[str] = None
    steps: Optional[List[str]] = None
    expected_result: Optional[str] = None
    priority: Optional[str] = Field(default=None, min_length=1, max_length=30)
    status: Optional[str] = Field(default=None, min_length=1, max_length=30)

class TestCaseResponse(BaseModel):
    id: int
    project_id: int
    srs_document_id: int
    srs_section_id: Optional[int] = None   # Truy vết ngược về đúng Section SRS
    code: str
    module: str
    title: str
    test_type: str
    preconditions: Optional[str]
    test_data: Optional[str]
    steps: List[str]
    expected_result: str
    priority: str
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

class GenerationJobResponse(BaseModel):
    id: int
    srs_document_id: int
    section_ids: List[int]
    status: str                            # pending | running | completed | failed
    progress: int                          # 0..100
    result: Optional[List[dict[str, Any]]] = None
    error: Optional[str] = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)