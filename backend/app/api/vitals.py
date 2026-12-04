"""Non-diagnostic vitals log and private document vault endpoints."""
import csv
import io
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_patient_access
from app.config import get_settings
from app.database import get_db
from app.models import DocumentItem, User, Vital
from app.services import ocr_service

router = APIRouter(tags=["records"])


class VitalCreateIn(BaseModel):
    vital_type: str = Field(pattern="^(bp|blood_sugar|weight|spo2)$")
    value_primary: float
    value_secondary: float | None = None
    unit: str = Field(min_length=1, max_length=24)
    context: str = ""
    target_min: float | None = None
    target_max: float | None = None
    recorded_at: datetime | None = None
    notes: str = ""


@router.get("/patients/{patient_id}/vitals")
def list_vitals(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db)
    rows = db.scalars(
        select(Vital).where(Vital.patient_id == p.id).order_by(Vital.recorded_at.desc())
    ).all()
    return {
        "disclaimer": (
            "Vitals log displays your self-entered numbers and trends only. "
            "It does not interpret results or give medical advice."
        ),
        "items": [
            {
                "id": v.id,
                "vital_type": v.vital_type,
                "value_primary": v.value_primary,
                "value_secondary": v.value_secondary,
                "unit": v.unit,
                "context": v.context,
                "target_min": v.target_min,
                "target_max": v.target_max,
                "recorded_at": v.recorded_at.isoformat(),
                "notes": v.notes,
            }
            for v in rows
        ],
    }


@router.post("/patients/{patient_id}/vitals", status_code=status.HTTP_201_CREATED)
def add_vital(
    patient_id: int,
    body: VitalCreateIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    v = Vital(
        patient_id=p.id,
        vital_type=body.vital_type,
        value_primary=body.value_primary,
        value_secondary=body.value_secondary,
        unit=body.unit.strip(),
        context=body.context.strip(),
        target_min=body.target_min,
        target_max=body.target_max,
        recorded_at=body.recorded_at or datetime.now(timezone.utc).replace(microsecond=0, tzinfo=None),
        notes=body.notes.strip(),
    )
    db.add(v)
    db.commit()
    db.refresh(v)
    return {
        "id": v.id,
        "vital_type": v.vital_type,
        "value_primary": v.value_primary,
        "value_secondary": v.value_secondary,
        "unit": v.unit,
        "context": v.context,
        "recorded_at": v.recorded_at.isoformat(),
    }


@router.delete("/vitals/{vital_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_vital(
    vital_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    v = db.get(Vital, vital_id)
    if not v:
        raise HTTPException(status_code=404, detail="Vital reading not found")
    require_patient_access(v.patient_id, user, db, allowed_roles=("owner",))
    db.delete(v)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/patients/{patient_id}/vitals/export.csv")
def export_vitals_csv(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db)
    rows = db.scalars(
        select(Vital).where(Vital.patient_id == p.id).order_by(Vital.recorded_at.desc())
    ).all()
    buf = io.StringIO()
    fields = [
        "recorded_at",
        "vital_type",
        "value_primary",
        "value_secondary",
        "unit",
        "context",
        "target_min",
        "target_max",
        "notes",
    ]
    w = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    w.writeheader()
    for v in rows:
        w.writerow(
            {
                "recorded_at": v.recorded_at.isoformat(),
                "vital_type": v.vital_type,
                "value_primary": v.value_primary,
                "value_secondary": v.value_secondary if v.value_secondary is not None else "",
                "unit": v.unit,
                "context": v.context,
                "target_min": v.target_min if v.target_min is not None else "",
                "target_max": v.target_max if v.target_max is not None else "",
                "notes": v.notes,
            }
        )
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="vitals_patient_{p.id}.csv"'},
    )


@router.get("/patients/{patient_id}/documents")
def list_documents(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db)
    docs = db.scalars(
        select(DocumentItem).where(DocumentItem.patient_id == p.id).order_by(DocumentItem.id.desc())
    ).all()
    return [
        {
            "id": d.id,
            "title": d.title,
            "doc_type": d.doc_type,
            "mime_type": d.mime_type,
            "uploaded_at": d.uploaded_at.isoformat(),
        }
        for d in docs
    ]


@router.post("/patients/{patient_id}/documents", status_code=status.HTTP_201_CREATED)
async def upload_document(
    patient_id: int,
    title: str = Form(...),
    doc_type: str = Form("lab_report"),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    data = await file.read()
    if not data or len(data) > ocr_service.MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="Document must be <= 10 MB")
    try:
        mime = ocr_service.sniff_mime(data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if mime == "application/pdf":
        target_dir = Path(get_settings().upload_dir) / "vault"
        target_dir.mkdir(parents=True, exist_ok=True)
        out_path = target_dir / f"{uuid.uuid4().hex}.pdf"
        out_path.write_bytes(data)
        stored_path = str(out_path)
    else:
        stored_path, mime = ocr_service.harden_and_save_image(data, subdir="vault")

    doc = DocumentItem(
        patient_id=p.id,
        title=title.strip()[:160],
        doc_type=doc_type.strip()[:32],
        file_path=stored_path,
        mime_type=mime,
    )
    db.add(doc)
    db.commit()
    db.refresh(doc)
    return {
        "id": doc.id,
        "title": doc.title,
        "doc_type": doc.doc_type,
        "mime_type": doc.mime_type,
        "uploaded_at": doc.uploaded_at.isoformat(),
    }


@router.get("/documents/{doc_id}/file")
def get_document_file(
    doc_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.get(DocumentItem, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    require_patient_access(doc.patient_id, user, db)
    p = Path(doc.file_path)
    if not p.exists():
        raise HTTPException(status_code=404, detail="Stored file missing")
    return FileResponse(p, media_type=doc.mime_type, filename=p.name)


@router.delete("/documents/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    doc_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = db.get(DocumentItem, doc_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    require_patient_access(doc.patient_id, user, db, allowed_roles=("owner",))
    ocr_service.safe_remove_file(doc.file_path)
    db.delete(doc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
