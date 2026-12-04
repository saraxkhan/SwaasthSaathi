"""Account export and full account deletion (DPDP privacy rights)."""
import json

from fastapi import APIRouter, Depends, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user
from app.database import get_db
from app.models import AuditLog, CareLink, Patient, ScanJob, User
from app.services import ocr_service, schedule_service

router = APIRouter(tags=["account"])


@router.get("/me/export")
def export_my_data(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    links = db.scalars(select(CareLink).where(CareLink.user_id == user.id)).all()
    patients_data = []
    for link in links:
        p = db.get(Patient, link.patient_id)
        if p:
            patients_data.append(json.loads(schedule_service.export_patient_json(db, p)))

    db.add(AuditLog(user_id=user.id, action="export_account"))
    db.commit()

    payload = {
        "disclaimer": "SwasthSaathi organises your records and reminders. It does not give medical advice.",
        "user": {
            "id": user.id,
            "email": user.email,
            "phone": user.phone,
            "full_name": user.full_name,
            "preferred_lang": user.preferred_lang,
            "consent_accepted_at": user.consent_accepted_at.isoformat()
            if user.consent_accepted_at
            else None,
        },
        "patients": patients_data,
    }
    return Response(
        content=json.dumps(payload, indent=2),
        media_type="application/json",
        headers={"Content-Disposition": 'attachment; filename="swasthsaathi_account_export.json"'},
    )


@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_my_account(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Delete user account, owned patients, prescriptions, dose logs, and uploaded files."""
    # Clean up uploaded scan files belonging to this user
    jobs = db.scalars(select(ScanJob).where(ScanJob.user_id == user.id)).all()
    for job in jobs:
        ocr_service.safe_remove_file(job.image_path)

    links = db.scalars(select(CareLink).where(CareLink.user_id == user.id, CareLink.role == "owner")).all()
    for link in links:
        patient = db.get(Patient, link.patient_id)
        if patient:
            for rx in patient.prescriptions:
                ocr_service.safe_remove_file(rx.image_path)
            for doc in patient.documents:
                ocr_service.safe_remove_file(doc.file_path)
            db.delete(patient)

    db.delete(user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
