from typing import Optional, List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.srs_document import SRSDocument
from app.models.test_case import TestCase
from app.schemas.test_case import (
    GenerateTestcaseRequest, TestCaseResponse, TestcaseUpdate
)
from app.services.ai_service import generate_testcase_from_srs

router = APIRouter(tags=["Test Cases"])

@router.post("/api/srs/{srs_id}/generate-test-cases", response_model=List[TestCaseResponse])
def generate_test_case(
    srs_id: int,
    payload: GenerateTestcaseRequest = GenerateTestcaseRequest(),
    db: Session = Depends(get_db),
):
    srs= db.query(SRSDocument).filter(SRSDocument.id == srs_id).first()

    if not srs:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu SRS")

    ai_reresult = generate_testcase_from_srs(
        srs_text=srs.raw_text,
        focus_feature=payload.focus_feature,
        max_cases=payload.max_cases,
    )

    existing_count = db.query(TestCase.code).filter(TestCase.project_id == srs.project_id).all();
    max_num = max(
    (int(code.split("-")[1]) for (code,) in existing_codes if "-" in code and code.split("-")[1].isdigit()),
    default=0,
)
    created_case = []
    for idx, item in enumerate(ai_reresult.test_case, start=1):
        tc = TestCase(
            project_id = srs.project_id,
            srs_document_id = srs.id,
            code=f"TC-{max_num + idx:03d}",
            module = item.module,
            title = item.title,
            test_type= item.test_type,
            preconditions = item.preconditions,
            test_data = item.test_data,
            steps = item.steps,
            expected_result = item.expected_result,
            priority = item.priority,
            status = "Draft",
        )
        db.add(tc)
        created_case.append(tc)

    db.commit()
    for tc in created_case:
        db.refresh(tc)
    return created_case

@router.get("/api/projects/{project_id}/test-cases", response_model=List[TestCaseResponse])
def list_test_cases(
    project_id: int,
    module: Optional[str] = None,
    test_type: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    query = db.query(TestCase).filter(TestCase.project_id == project_id)
    if module:
        query = query.filter(TestCase.module == module)
    if test_type:
        query = query.filter(TestCase.test_type == test_type)
    if status:
        query = query.filter(TestCase.status == status)
    return query.order_by(TestCase.id.asc()).all()

@router.patch("/api/test-cases/{test_case_id}", response_model=TestCaseResponse)
def update_test_case(
    test_case_id: int,
    payload: TestcaseUpdate,
    db: Session = Depends(get_db),
):
    tc = db.query(TestCase).filter(TestCase.id == test_case_id).first()
    if not tc:
        raise HTTPException(status_code=404, detail="Không tìm thấy Test Case")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(tc, field, value)
    db.commit()
    db.refresh(tc)
    return tc

@router.delete("/api/test-cases/{test_case_id}")
def delete_test_case(test_case_id: int, db: Session = Depends(get_db)):
    tc = db.query(TestCase).filter(TestCase.id == test_case_id).first()
    if not tc:
        raise HTTPException(status_code=404, detail="Không tìm thấy Test Case")
    db.delete(tc)
    db.commit()
    return {"message": f"Đã xóa Test Case {tc.code}"}