
from app.database import get_db
from app.models.project import Project
from app.models.srs_document import SRSDocument
from app.models.srs_section import SRSSection
from app.models.test_case import TestCase
from app.schemas.srs_document import (
    SRSDocumentListItem,
    SRSDocumentResponse,
    SRSSectionListResponse,
    SRSSectionResponse,
    SRSSectionUpdate,
)
from app.services.srs_parser import parse_srs_file
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy import func
from sqlalchemy.orm import Session

GLOBAL_CONTEXT_MAX_CHARS = 8000

router = APIRouter(tags=["SRS Documents"])


@router.post("/api/project/{project_id}/srs", response_model=SRSDocumentResponse)
async def upload_srs(
    project_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")

    if not file.filename or not file.filename.strip():
        raise HTTPException(status_code=400, detail="Tên file không hợp lệ")

    safe_filename = file.filename.strip()[:255]
    content = await file.read()
    raw_text, parsed_sections = parse_srs_file(safe_filename, content)

    srs = SRSDocument(
        project_id=project_id,
        filename=safe_filename,
        raw_text=raw_text,
    )
    db.add(srs)
    db.flush()

    order_to_id = {}
    total_global_chars = 0
    for sec in parsed_sections:
        # Chỉ tự động đánh dấu Mở đầu là global_context nếu không vượt ngân sách
        is_global = sec.is_global_context and (
            total_global_chars + sec.char_count <= GLOBAL_CONTEXT_MAX_CHARS
        )
        if is_global:
            total_global_chars += sec.char_count

        db_sec = SRSSection(
            srs_document_id=srs.id,
            parent_id=order_to_id.get(sec.parent_index) if sec.parent_index else None,
            level=sec.level,
            order_index=sec.order_index,
            heading=sec.heading,
            content=sec.content,
            char_count=sec.char_count,
            is_global_context=is_global,
            source_type=sec.source_type,
            content_hash=sec.content_hash,
        )
        db.add(db_sec)
        db.flush()
        order_to_id[sec.order_index] = db_sec.id

    db.commit()
    db.refresh(srs)
    return srs


@router.get("/api/project/{project_id}/srs", response_model=list[SRSDocumentListItem])
def list_srs(project_id: int, db: Session = Depends(get_db)):
    project = db.query(Project).filter(Project.id == project_id).first()
    if not project:
        raise HTTPException(status_code=404, detail="Không tìm thấy dự án")
    return (
        db.query(SRSDocument)
        .filter(SRSDocument.project_id == project_id)
        .order_by(SRSDocument.id.desc())
        .all()
    )


@router.get("/api/srs/{srs_id}/sections", response_model=SRSSectionListResponse)
def list_srs_sections(srs_id: int, db: Session = Depends(get_db)):
    srs = db.query(SRSDocument).filter(SRSDocument.id == srs_id).first()
    if not srs:
        raise HTTPException(status_code=404, detail="Không tìm thấy tài liệu SRS")

    sections = (
        db.query(SRSSection)
        .filter(SRSSection.srs_document_id == srs_id)
        .order_by(SRSSection.order_index.asc())
        .all()
    )

    counts_rows = (
        db.query(TestCase.srs_section_id, func.count(TestCase.id))
        .filter(TestCase.srs_document_id == srs_id, TestCase.srs_section_id.isnot(None))
        .group_by(TestCase.srs_section_id)
        .all()
    )
    tc_count_map = {sec_id: count for sec_id, count in counts_rows}

    section_responses = []
    functional_total = 0
    covered_count = 0
    total_global_chars = 0

    for sec in sections:
        tc_count = tc_count_map.get(sec.id, 0)
        if sec.is_global_context:
            total_global_chars += sec.char_count
        else:
            functional_total += 1
            if tc_count > 0:
                covered_count += 1

        item = SRSSectionResponse.model_validate(sec)
        item.test_case_count = tc_count
        section_responses.append(item)

    coverage_pct = (
        round((covered_count / functional_total) * 100, 1)
        if functional_total > 0
        else 0.0
    )

    return SRSSectionListResponse(
        srs_document_id=srs_id,
        total_sections=len(sections),
        total_functional_sections=functional_total,
        covered_sections=covered_count,
        coverage_percent=coverage_pct,
        total_global_context_chars=total_global_chars,
        global_context_limit=GLOBAL_CONTEXT_MAX_CHARS,
        sections=section_responses,
    )


@router.patch("/api/srs/sections/{section_id}", response_model=SRSSectionResponse)
def update_srs_section(
    section_id: int,
    payload: SRSSectionUpdate,
    db: Session = Depends(get_db),
):
    sec = db.query(SRSSection).filter(SRSSection.id == section_id).first()
    if not sec:
        raise HTTPException(status_code=404, detail="Không tìm thấy Section")

    if payload.is_global_context is True and not sec.is_global_context:
        current_global_chars = (
            db.query(func.coalesce(func.sum(SRSSection.char_count), 0))
            .filter(
                SRSSection.srs_document_id == sec.srs_document_id,
                SRSSection.is_global_context.is_(True),
            )
            .scalar()
        )
        if current_global_chars + sec.char_count > GLOBAL_CONTEXT_MAX_CHARS:
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Vượt quá ngân sách Ngữ cảnh chung ({current_global_chars + sec.char_count}"
                    f"/{GLOBAL_CONTEXT_MAX_CHARS} ký tự). Hãy bỏ chọn bớt mục cũ."
                ),
            )

    if payload.is_global_context is not None:
        sec.is_global_context = payload.is_global_context
    if payload.heading is not None:
        cleaned_heading = payload.heading.strip()
        if not cleaned_heading:
            raise HTTPException(
                status_code=400, detail="Tiêu đề Section không được để trống"
            )
        sec.heading = cleaned_heading[:500]

    db.commit()
    db.refresh(sec)

    tc_count = (
        db.query(func.count(TestCase.id))
        .filter(TestCase.srs_section_id == sec.id)
        .scalar()
        or 0
    )
    resp = SRSSectionResponse.model_validate(sec)
    resp.test_case_count = tc_count
    return resp
