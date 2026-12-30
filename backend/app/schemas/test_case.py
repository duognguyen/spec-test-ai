from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class GeneratedTestcaseItem(BaseModel):
    module: str
    title: str
    test_type: str
    preconditions: str
    test_data: str
    steps: list[str]
    expected_result: str
    priority: str


class GeneratedTestcaseList(BaseModel):
    test_case: list[GeneratedTestcaseItem]


class GenerateTestcaseRequest(BaseModel):
    # Danh sách ID các section muốn sinh. Nếu bỏ trống -> tự chọn toàn bộ mục chức năng (is_global_context=False)
    section_ids: list[int] | None = None
    max_cases_per_section: int = Field(default=6, ge=1, le=20)


class TestcaseUpdate(BaseModel):
    module: str | None = Field(default=None, min_length=1, max_length=150)
    title: str | None = Field(default=None, min_length=1, max_length=300)
    test_type: str | None = Field(default=None, min_length=1, max_length=50)
    preconditions: str | None = None
    test_data: str | None = None
    steps: list[str] | None = None
    expected_result: str | None = None
    priority: str | None = Field(default=None, min_length=1, max_length=30)
    status: str | None = Field(default=None, min_length=1, max_length=30)


class TestCaseResponse(BaseModel):
    id: int
    project_id: int
    srs_document_id: int
    srs_section_id: int | None = None  # Truy vết ngược về đúng Section SRS
    code: str
    module: str
    title: str
    test_type: str
    preconditions: str | None
    test_data: str | None
    steps: list[str]
    expected_result: str
    priority: str
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class GenerationJobResponse(BaseModel):
    id: int
    srs_document_id: int
    section_ids: list[int]
    status: str  # pending | running | completed | failed
    progress: int  # 0..100
    result: list[dict[str, Any]] | None = None
    error: str | None = None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
