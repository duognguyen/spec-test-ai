from datetime import datetime
from typing import List, Optional
from pydantic import BaseModel, ConfigDict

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
    focus_feature: Optional[str]=None
    max_cases: int = 10

class TestcaseUpdate(BaseModel):
    module: Optional[str] = None
    title: Optional[str] = None
    test_type: Optional[str] = None
    preconditions: Optional[str] = None
    test_data: Optional[str] = None
    steps: Optional[List[str]] = None
    expected_result: Optional[str] = None
    priority: Optional[str] = None
    status: Optional[str] = None    

class TestCaseResponse(BaseModel):
    id: int
    project_id: int
    srs_document_id: int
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