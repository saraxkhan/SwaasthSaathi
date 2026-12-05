"""Prescription scan upload, threadpool OCR, re-parse, image serve, and human-in-the-loop confirm."""
import asyncio
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_patient_access
from app.auth.security import decrypt_sensitive, encrypt_sensitive, limiter
from app.core import extractor
from app.database import SessionLocal, get_db
from app.models import Medicine, Prescription, ScanJob, User
from app.schemas import ConfirmScanIn, MedicineDraft, PrescriptionOut, ScanJobOut
from app.schemas.schemas import MedicineOut
from app.services import medicine_catalog, ocr_service, schedule_service

router = APIRouter(tags=["scans"])


def _run_job_sync(job_id: str, slot_times: dict | None, ai_consent: bool = False) -> None:
    db = SessionLocal()
    try:
        job = db.get(ScanJob, job_id)
        if not job:
            return
        job.status = "processing"
        db.commit()
        res = ocr_service.run_ocr_pipeline(
            job.image_path, mode=job.mode, slot_times=slot_times, ai_consent=ai_consent
        )
        job.raw_text = encrypt_sensitive(res["raw_text"])
        job.word_boxes_json = json.dumps(res["word_boxes"])
        job.draft_json = json.dumps(
            {
                "doctor": res["doctor"],
                "rx_date": res["rx_date"],
                "followup_days": res["followup_days"],
                "medicines": res["medicines"],
                "duplicate_warnings": res["duplicate_warnings"],
                "ai_suggested": res["ai_suggested"],
            }
        )
        job.status = "ready"
        db.commit()
    except Exception as exc:
        job = db.get(ScanJob, job_id)
        if job:
            job.status = "failed"
            job.error = str(exc)[:300]
            db.commit()
    finally:
        db.close()


def _job_to_out(job: ScanJob) -> ScanJobOut:
    draft = json.loads(job.draft_json) if job.draft_json else {}
    boxes = json.loads(job.word_boxes_json) if job.word_boxes_json else []
    meds = [
        MedicineDraft(
            name=m.get("name", ""),
            generic_name=m.get("generic_name"),
            dose=m.get("dose", ""),
            form=m.get("form", ""),
            times=m.get("times", []),
            food=m.get("food", ""),
            duration_days=m.get("duration_days"),
            notes=m.get("notes", ""),
            confidence=m.get("confidence"),
            needs_check=bool(m.get("needs_check", False)),
            known=bool(m.get("known", False)),
            line=m.get("line", ""),
        )
        for m in draft.get("medicines", [])
    ]
    return ScanJobOut(
        id=job.id,
        patient_id=job.patient_id,
        status=job.status,
        mode=job.mode,
        raw_text=decrypt_sensitive(job.raw_text),
        doctor=draft.get("doctor", ""),
        rx_date=draft.get("rx_date", ""),
        followup_days=draft.get("followup_days"),
        ai_suggested=bool(draft.get("ai_suggested", False)),
        handwriting_notice=True,
        medicines=meds,
        word_boxes=boxes,
        duplicate_warnings=draft.get("duplicate_warnings", []),
        error=job.error,
    )


@router.post("/scans", response_model=ScanJobOut, status_code=status.HTTP_202_ACCEPTED)
@limiter.limit("20/minute")
async def upload_scan(
    request: Request,
    patient_id: int = Form(...),
    mode: str = Form("auto"),
    ai_consent: bool = Form(False),
    async_ocr: bool = Form(False),
    file: UploadFile = File(...),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    patient, _link = require_patient_access(patient_id, user, db, allowed_roles=("owner",))
    chosen_mode = ocr_service.default_extraction_mode() if mode == "auto" else mode
    if chosen_mode not in ("rules", "hybrid", "ner"):
        raise HTTPException(status_code=400, detail="Invalid extraction mode")
    data = await file.read()
    try:
        stored_path, _mime = ocr_service.harden_and_save_image(data, subdir="scans")
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    job_id = str(uuid.uuid4())
    job = ScanJob(
        id=job_id,
        patient_id=patient.id,
        user_id=user.id,
        status="pending",
        mode=chosen_mode,
        image_path=stored_path,
    )
    db.add(job)
    db.commit()

    slot_times = ocr_service.parse_slot_times(patient.slot_times_json)
    if async_ocr:
        asyncio.get_running_loop().run_in_executor(None, _run_job_sync, job_id, slot_times, ai_consent)
    else:
        await asyncio.to_thread(_run_job_sync, job_id, slot_times, ai_consent)

    db.expire_all()
    fresh = db.get(ScanJob, job_id)
    assert fresh is not None
    return _job_to_out(fresh)


@router.get("/scans/{scan_id}", response_model=ScanJobOut)
def get_scan(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(ScanJob, scan_id)
    if not job:
        raise HTTPException(status_code=404, detail="Scan job not found")
    require_patient_access(job.patient_id, user, db)
    return _job_to_out(job)


@router.get("/scans/{scan_id}/image")
def get_scan_image(
    scan_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(ScanJob, scan_id)
    if not job or not job.image_path or not Path(job.image_path).exists():
        raise HTTPException(status_code=404, detail="Scan image not available")
    require_patient_access(job.patient_id, user, db)
    return Response(content=Path(job.image_path).read_bytes(), media_type="image/png")


@router.post("/scans/{scan_id}/reparse", response_model=ScanJobOut)
async def reparse_scan(
    scan_id: str,
    mode: str = Form("rules"),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    job = db.get(ScanJob, scan_id)
    if not job or not job.image_path or not Path(job.image_path).exists():
        raise HTTPException(status_code=404, detail="Stored scan image not found")
    patient, _ = require_patient_access(job.patient_id, user, db, allowed_roles=("owner",))
    if mode not in ("rules", "hybrid", "ner"):
        raise HTTPException(status_code=400, detail="Invalid extraction mode")
    job.mode = mode
    db.commit()
    slot_times = ocr_service.parse_slot_times(patient.slot_times_json)
    await asyncio.to_thread(_run_job_sync, scan_id, slot_times, False)
    db.expire_all()
    fresh = db.get(ScanJob, scan_id)
    assert fresh is not None
    return _job_to_out(fresh)


@router.get("/patients/{patient_id}/scans", response_model=list[ScanJobOut])
def list_patient_scans(
    patient_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    p, _ = require_patient_access(patient_id, user, db)
    jobs = db.scalars(
        select(ScanJob).where(ScanJob.patient_id == p.id).order_by(ScanJob.created_at.desc()).limit(20)
    ).all()
    return [_job_to_out(j) for j in jobs]


@router.get("/medicines/catalog")
def search_medicines_catalog(q: str = ""):
    """Search 430+ Indian generics & brand mappings for autocomplete only (no medical advice)."""
    return medicine_catalog.search_catalog(q, limit=25)


@router.post("/scans/{scan_id}/confirm", response_model=PrescriptionOut, status_code=status.HTTP_201_CREATED)
def confirm_scan(
    scan_id: str,
    body: ConfirmScanIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Human-in-the-loop confirmation: extracted medicines are saved ONLY when user confirms."""
    job = db.get(ScanJob, scan_id)
    if not job:
        raise HTTPException(status_code=404, detail="Scan job not found")
    patient, _ = require_patient_access(job.patient_id, user, db, allowed_roles=("owner",))
    if job.status == "confirmed":
        raise HTTPException(status_code=409, detail="Scan job already confirmed")

    today_iso = schedule_service.patient_now(patient).date().isoformat()
    start_iso = extractor.normalize_date(body.start_date or "") or today_iso
    rx_date_iso = extractor.normalize_date(body.rx_date or "") or start_iso

    kept_path = job.image_path if body.keep_image else None
    rx = Prescription(
        patient_id=patient.id,
        doctor=encrypt_sensitive(body.doctor.strip() or None),
        rx_date=rx_date_iso,
        followup_days=body.followup_days,
        image_path=kept_path,
        raw_text=job.raw_text,
        extraction_mode=job.mode,
        ai_suggested=False,
    )
    db.add(rx)
    db.flush()

    out_meds: list[MedicineOut] = []
    for m in body.medicines:
        generic = m.generic_name or medicine_catalog.resolve_generic(m.name)
        med = Medicine(
            prescription_id=rx.id,
            name=m.name.strip(),
            generic_name=generic,
            dose=m.dose.strip(),
            form=m.form.strip(),
            times_csv=",".join(t.strip() for t in m.times if t.strip()),
            food=m.food.strip(),
            duration_days=m.duration_days,
            start_date=start_iso,
            notes=m.notes,
            confidence=m.confidence,
            needs_check=m.needs_check,
        )
        db.add(med)
        db.flush()
        out_meds.append(
            MedicineOut(
                id=med.id,
                prescription_id=med.prescription_id,
                name=med.name,
                generic_name=med.generic_name,
                dose=med.dose,
                form=med.form,
                times=[t for t in med.times_csv.split(",") if t],
                food=med.food,
                duration_days=med.duration_days,
                start_date=med.start_date,
                notes=med.notes,
                confidence=med.confidence,
                needs_check=med.needs_check,
                paused=med.paused,
            )
        )

    job.status = "confirmed"
    job.confirmed_at = datetime.now(timezone.utc).replace(tzinfo=None)
    job.delete_after_confirm = not body.keep_image
    db.commit()

    # Schedule today's dose events right away
    schedule_service.ensure_dose_events_for_date(db, patient, schedule_service.patient_now(patient).date())

    if not body.keep_image:
        ocr_service.safe_remove_file(job.image_path)

    return PrescriptionOut(
        id=rx.id,
        patient_id=rx.patient_id,
        doctor=decrypt_sensitive(rx.doctor),
        rx_date=rx.rx_date,
        followup_days=rx.followup_days,
        extraction_mode=rx.extraction_mode,
        ai_suggested=rx.ai_suggested,
        medicines=out_meds,
    )
