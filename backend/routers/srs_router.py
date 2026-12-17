from typing import List
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.project import Project
from app.models.srs_document import SRSDocument
from app.schemas.srs_document import SRSDocumentResponse
from app.services.srs_parser import extract_text_from_file

router = APIRouter(prefix="api/project/{project_id}/srs", tags=["SRS_Document"])

@router.post("", response_model=SRSDocumentResponse)
async def upload_srs(
    project_id: int,
    file: UploadFile=File(...),
    db: Session = Depends(get_db),
):
    project = db.query(Project).filter(project_id=project_id).first()
    if not project:
        raise HTTPException(status_code=400, detail="Khong tim thay du an")
    content = await file.read()
    raw_text = extract_text_from_file(file.filename, content)
    if not raw_text:
        raise HTTPException(status_code=404, detail="File khong co noi dung van ban")

    srs = SRSDocument(
       project_id= project_id,
       filename = file.filename,
       raw_text = raw_text,
    )

    db.add(srs)
    db.commit()
    db.refresh(srs)
    return srs

@router.get("", response_model=List[SRSDocumentResponse])
def list_srs(project_id: int, db: Session= Depends(get_db)):
    return(
        db.query(SRSDocument)
        .filter(SRSDocument, project_id=project_id)
        .order_by(SRSDocument.id.desc())
        .all()
    )