
from app.database import SessionLocal, get_db
from app.models.generation_job import GenerationJob
from app.models.project import Project
from app.models.srs_document import SRSDocument
from app.models.srs_section import SRSSection
from app.models.test_case import TestCase
from app.schemas.test_case import (
    GenerateTestcaseRequest,
    GenerationJobResponse,
    TestCaseResponse,
    TestcaseUpdate,
)
from app.services.ai_service import generate_testcases_for_section
from app.services.excel_service import export_test_cases_to_excel
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

router = APIRouter(tags=["Test Cases"])


def _run_generation_job(job_id: int, max_cases_per_section: int):
    """Hàm chạy nền xử lý từng section và cập nhật tiến độ vào bảng generation_jobs."""
    db = SessionLocal()
    try:
        job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
        if not job:
            return

        job.status = "running"
        db.commit()

        srs = (
            db.query(SRSDocument).filter(SRSDocument.id == job.srs_document_id).first()
        )
        target_sections = (
            db.query(SRSSection)
            .filter(SRSSection.id.in_(job.section_ids))
            .order_by(SRSSection.order_index.asc())
            .all()
        )
        if not srs or not target_sections:
            job.status = "failed"
            job.error = "Không tìm thấy tài liệu SRS hoặc section mục tiêu"
            db.commit()
            return

        # Lấy toàn bộ mục Ngữ cảnh chung của tài liệu SRS này
        global_sections = (
            db.query(SRSSection)
            .filter(
                SRSSection.srs_document_id == job.srs_document_id,
                SRSSection.is_global_context.is_(True),
            )
            .order_by(SRSSection.order_index.asc())
            .all()
        )

        per_section_results = []
        total = len(target_sections)

        for idx, sec in enumerate(target_sections, start=1):
            try:
                # Tránh gửi lặp 2 lần nếu mục đang chọn cũng chính là mục Global Context
                global_text = "\n\n".join(
                    f"[{g.heading}]\n{g.content}"
                    for g in global_sections
                    if g.id != sec.id
                )

                ai_items = generate_testcases_for_section(
                    section_heading=sec.heading,
                    section_content=sec.content,
                    global_context=global_text,
                    max_cases=max_cases_per_section,
                )

                existing_codes = (
                    db.query(TestCase.code)
                    .filter(TestCase.project_id == srs.project_id)
                    .all()
                )
                max_num = max(
                    (
                        int(c[0].split("-")[-1])
                        for c in existing_codes
                        if c[0]
                        and c[0].startswith("TC-")
                        and c[0].split("-")[-1].isdigit()
                    ),
                    default=0,
                )
                for offset, item in enumerate(ai_items, start=1):
                    tc = TestCase(
                        project_id=srs.project_id,
                        srs_document_id=srs.id,
                        srs_section_id=sec.id,  # Gắn chặt Section ID để tính Coverage!
                        code=f"TC-{max_num + offset:03d}",
                        module=item.module.strip()[:150],
                        title=item.title.strip()[:300],
                        test_type=item.test_type.strip()[:50],
                        preconditions=item.preconditions,
                        test_data=item.test_data,
                        steps=item.steps,
                        expected_result=item.expected_result,
                        priority=item.priority.strip()[:30],
                        status="Draft",
                    )
                    db.add(tc)
                db.commit()

                per_section_results.append(
                    {
                        "section_id": sec.id,
                        "heading": sec.heading,
                        "status": "success",
                        "tc_count": len(ai_items),
                        "error": None,
                    }
                )
            except Exception as sec_err:
                db.rollback()
                per_section_results.append(
                    {
                        "section_id": sec.id,
                        "heading": sec.heading,
                        "status": "failed",
                        "tc_count": 0,
                        "error": str(sec_err),
                    }
                )

            job.progress = int((idx / total) * 100)
            job.result = list(per_section_results)
            db.commit()

        # Nếu tất cả các mục đều fail -> job failed, ngược lại -> completed
        all_failed = all(r["status"] == "failed" for r in per_section_results)
        job.status = "failed" if all_failed else "completed"
        job.progress = 100
        db.commit()
    except Exception as e:
        db.rollback()
        job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
        if job:
            job.status = "failed"
            job.error = str(e)
            db.commit()
    finally:
        db.close()


@router.post(
    "/api/srs/{srs_id}/generate-test-cases", response_model=GenerationJobResponse
)
def start_generate_test_cases(
    srs_id: int,
    background_tasks: BackgroundTasks,
    payload: GenerateTestcaseRequest = GenerateTestcaseRequest(),
    db: Session = Depends(get_db),
):
    srs = db.query(SRSDocument).filter(SRSDocument.id == srs_id).first()
    if not srs:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu SRS")

    if payload.section_ids:
        # Kiểm tra toàn vẹn: mọi section_id phải thuộc đúng srs_id này
        valid_sections = (
            db.query(SRSSection.id)
            .filter(
                SRSSection.srs_document_id == srs_id,
                SRSSection.id.in_(payload.section_ids),
            )
            .all()
        )
        valid_ids = [row[0] for row in valid_sections]
        if len(valid_ids) != len(set(payload.section_ids)):
            raise HTTPException(
                status_code=400,
                detail="Một hoặc nhiều section_ids không thuộc tài liệu SRS này",
            )
        target_ids = valid_ids
    else:
        # Mặc định chọn toàn bộ mục chức năng (bỏ qua mục Global Context)
        rows = (
            db.query(SRSSection.id)
            .filter(
                SRSSection.srs_document_id == srs_id,
                SRSSection.is_global_context.is_(False),
            )
            .order_by(SRSSection.order_index.asc())
            .all()
        )
        target_ids = [row[0] for row in rows]

    if not target_ids:
        raise HTTPException(
            status_code=400, detail="Không có mục chức năng nào để sinh Test Case"
        )

    job = GenerationJob(
        srs_document_id=srs_id,
        section_ids=target_ids,
        status="pending",
        progress=0,
    )
    db.add(job)
    db.commit()
    db.refresh(job)

    # Đẩy việc nặng vào chạy nền, trả về ngay job_id cho Client
    background_tasks.add_task(
        _run_generation_job, job.id, payload.max_cases_per_section
    )
    return job


@router.get("/api/jobs/{job_id}", response_model=GenerationJobResponse)
def get_generation_job(job_id: int, db: Session = Depends(get_db)):
    job = db.query(GenerationJob).filter(GenerationJob.id == job_id).first()
    if not job:
        raise HTTPException(status_code=404, detail="Không tìm thấy job")
    return job


@router.get(
    "/api/projects/{project_id}/test-cases", response_model=list[TestCaseResponse]
)
def list_test_cases(
    project_id: int,
    srs_section_id: int | None = None,
    module: str | None = None,
    test_type: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    query = db.query(TestCase).filter(TestCase.project_id == project_id)
    if srs_section_id is not None:
        query = query.filter(TestCase.srs_section_id == srs_section_id)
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


@router.get("/api/projects/{project_id}/test-cases/export")
def export_test_cases(
    project_id: int,
    srs_section_id: int | None = None,
    module: str | None = None,
    test_type: str | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    query = (
        db.query(TestCase, SRSSection.heading)
        .outerjoin(SRSSection, TestCase.srs_section_id == SRSSection.id)
        .filter(TestCase.project_id == project_id)
    )
    if srs_section_id is not None:
        query = query.filter(TestCase.srs_section_id == srs_section_id)
    if module:
        query = query.filter(TestCase.module == module)
    if test_type:
        query = query.filter(TestCase.test_type == test_type)
    if status:
        query = query.filter(TestCase.status == status)

    rows = query.order_by(TestCase.id.asc()).all()
    if not rows:
        raise HTTPException(
            status_code=404, detail="Không có Test Case nào để xuất Excel"
        )

    excel_buffer = export_test_cases_to_excel(rows)
    filename = f"test_cases_project_{project_id}.xlsx"

    return StreamingResponse(
        excel_buffer,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
