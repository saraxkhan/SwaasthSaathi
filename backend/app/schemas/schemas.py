"""Pydantic v2 schemas for SwasthSaathi REST API."""
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class HealthOut(BaseModel):
    status: str
    database: str
    tesseract: str
    disclaimer: str


class VersionOut(BaseModel):
    version: str
    env: str


class PatientCreateIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    age: int | None = Field(default=None, ge=0, le=120)
    timezone: str = "Asia/Kolkata"
    slot_times: dict[str, str] | None = None


class PatientUpdateIn(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    age: int | None = Field(default=None, ge=0, le=120)
    timezone: str | None = None
    slot_times: dict[str, str] | None = None
    quiet_start: str | None = None
    quiet_end: str | None = None
    paused_until: datetime | None = None
    emergency_card: dict[str, Any] | None = None


class PatientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    age: int | None
    family_code: str | None
    timezone: str
    slot_times: dict[str, str] | None = None
    quiet_start: str | None = None
    quiet_end: str | None = None
    paused_until: datetime | None = None
    role: str = "owner"


class MedicineDraft(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    generic_name: str | None = None
    dose: str = ""
    form: str = ""
    times: list[str] = Field(default_factory=list)
    food: str = ""
    duration_days: int | None = Field(default=None, ge=1, le=3650)
    notes: str = ""
    confidence: float | None = None
    needs_check: bool = False
    known: bool = False
    line: str = ""


class ScanJobOut(BaseModel):
    id: str
    patient_id: int
    status: str
    mode: str
    raw_text: str | None = None
    doctor: str = ""
    rx_date: str = ""
    followup_days: int | None = None
    ai_suggested: bool = False
    handwriting_notice: bool = True
    medicines: list[MedicineDraft] = Field(default_factory=list)
    word_boxes: list[dict[str, Any]] = Field(default_factory=list)
    duplicate_warnings: list[str] = Field(default_factory=list)
    error: str | None = None


class ConfirmScanIn(BaseModel):
    doctor: str = ""
    rx_date: str = ""
    followup_days: int | None = Field(default=None, ge=1, le=365)
    start_date: str | None = None
    keep_image: bool = False
    medicines: list[MedicineDraft] = Field(min_length=1)


class MedicineUpdateIn(BaseModel):
    name: str | None = None
    dose: str | None = None
    form: str | None = None
    times: list[str] | None = None
    food: str | None = None
    duration_days: int | None = Field(default=None, ge=1, le=3650)
    notes: str | None = None
    paused: bool | None = None


class MedicineOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    prescription_id: int
    name: str
    generic_name: str | None
    dose: str
    form: str
    times: list[str]
    food: str
    duration_days: int | None
    start_date: str
    notes: str
    confidence: float | None
    needs_check: bool
    paused: bool


class PrescriptionOut(BaseModel):
    id: int
    patient_id: int
    doctor: str | None
    rx_date: str
    followup_days: int | None
    extraction_mode: str
    ai_suggested: bool
    medicines: list[MedicineOut]


class DoseItemOut(BaseModel):
    dose_event_id: int
    med_id: int
    name: str
    dose: str
    form: str = ""
    time: str
    date: str
    food: str
    status: str
    risk: float | None = None
    high_risk: bool = False
    skip_reason: str | None = None
    snoozed_until: datetime | None = None


class TodayScheduleOut(BaseModel):
    patient_id: int
    date: str
    timezone: str
    adherence_percent: float
    doses: list[DoseItemOut]
    disclaimer: str


class DoseActionIn(BaseModel):
    reason: str = ""
    snooze_minutes: int = Field(default=15, ge=5, le=120)
    client_event_id: str | None = None
    acted_at: datetime | None = None


class AdherenceOut(BaseModel):
    patient_id: int
    range_days: int
    adherence_percent: float
    taken_count: int
    missed_count: int
    skipped_count: int
    total_due: int
    current_streak_days: int
    best_streak_days: int
    most_missed_slot: str | None
    daily: list[dict[str, Any]]
    per_medicine: list[dict[str, Any]]


class RefillAlertOut(BaseModel):
    med_id: int
    name: str
    dose: str
    days_left: int
    ends_on: str
    pills_remaining_estimate: int | None = None


class FollowupAlertOut(BaseModel):
    prescription_id: int
    doctor: str
    due_on: str
    days_left: int
