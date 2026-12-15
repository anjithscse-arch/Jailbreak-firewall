"""Model lifecycle and metadata schemas."""

from datetime import datetime
from typing import Optional
from pydantic import BaseModel


class ModelMetadataResponse(BaseModel):
    id: int
    model_name: str
    model_type: str
    version: str
    accuracy: Optional[float] = None
    precision: Optional[float] = None
    recall: Optional[float] = None
    f1_score: Optional[float] = None
    trained_at: datetime
    artifact_path: str
    active: bool

    class Config:
        from_attributes = True
