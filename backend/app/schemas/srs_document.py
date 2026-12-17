from datetime import datetime
from pydantic import BaseModel, ConfigDict

class SRSDocumentResponse(BaseModel):
    id: int
    project_id: int
    file_name: str
    raw_text: str
    upload_at: datetime

    model_config= ConfigDict(from_attributes=True)