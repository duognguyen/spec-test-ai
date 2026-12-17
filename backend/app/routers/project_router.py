from typing import List
from fastapi import APIRouter, Depends, UploadFile, File, HTTPException
from sqlalchemy.orm import Session
from app.database import get_db
from app.models.project import Project
from app.schemas.project import ProjectCreate, ProjectResponse

router = APIRouter(prefix="/api/projects", tags=["Projects"])
@router.post("",response_model=ProjectResponse)
def create_project(payload: ProjectCreate, db: Session=Depends(get_db)):
    project = Project(name = payload.name, description = payload.description )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project

@router.get("", response_model=List[ProjectResponse])
def list_project(db: Session=Depends(get_db)):
    return db.query(Project).order_by(Project.id.desc()).all()