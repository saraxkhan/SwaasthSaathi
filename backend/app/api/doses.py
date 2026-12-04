"""Dose action endpoints: take, skip, snooze, undo."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.auth.deps import get_current_user, require_patient_access
from app.database import get_db
from app.models import DoseEvent, User
from app.schemas import DoseActionIn
from app.services import schedule_service

router = APIRouter(tags=["doses"])


def _get_owned_event(dose_event_id: int, user: User, db: Session) -> DoseEvent:
    ev = db.get(DoseEvent, dose_event_id)
    if not ev:
        raise HTTPException(status_code=404, detail="Dose event not found")
    require_patient_access(ev.patient_id, user, db, allowed_roles=("owner",))
    return ev


@router.post("/doses/{dose_id}/take")
def take_dose(
    dose_id: int,
    body: DoseActionIn | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = _get_owned_event(dose_id, user, db)
    b = body or DoseActionIn()
    ev = schedule_service.apply_dose_action(
        db, ev, "take", client_event_id=b.client_event_id, acted_at=b.acted_at
    )
    return {"id": ev.id, "status": ev.status, "acted_at": ev.acted_at}


@router.post("/doses/{dose_id}/skip")
def skip_dose(
    dose_id: int,
    body: DoseActionIn | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = _get_owned_event(dose_id, user, db)
    b = body or DoseActionIn()
    ev = schedule_service.apply_dose_action(
        db, ev, "skip", reason=b.reason, client_event_id=b.client_event_id, acted_at=b.acted_at
    )
    return {"id": ev.id, "status": ev.status, "skip_reason": ev.skip_reason, "acted_at": ev.acted_at}


@router.post("/doses/{dose_id}/snooze")
def snooze_dose(
    dose_id: int,
    body: DoseActionIn | None = None,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = _get_owned_event(dose_id, user, db)
    b = body or DoseActionIn()
    ev = schedule_service.apply_dose_action(
        db,
        ev,
        "snooze",
        snooze_minutes=b.snooze_minutes,
        client_event_id=b.client_event_id,
        acted_at=b.acted_at,
    )
    return {"id": ev.id, "status": ev.status, "snoozed_until": ev.snoozed_until}


@router.post("/doses/{dose_id}/undo")
def undo_dose(
    dose_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    ev = _get_owned_event(dose_id, user, db)
    ev = schedule_service.apply_dose_action(db, ev, "undo")
    return {"id": ev.id, "status": ev.status}
