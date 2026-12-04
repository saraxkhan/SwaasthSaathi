"""Phase 8 tests: vitals log, CSV export, document vault, duplicate ingredients, PDF report, full export/delete."""
from pathlib import Path

import pytest


@pytest.mark.asyncio
async def test_vitals_documents_duplicates_and_pdf(client):
    pid = (await client.post("/api/v1/patients", json={"name": "Kiran", "age": 58})).json()["id"]

    # 1. Vitals log CRUD + non-diagnostic disclaimer + CSV export
    rv = await client.post(
        f"/api/v1/patients/{pid}/vitals",
        json={
            "vital_type": "bp",
            "value_primary": 128,
            "value_secondary": 82,
            "unit": "mmHg",
            "context": "resting",
            "target_min": 90,
            "target_max": 130,
        },
    )
    assert rv.status_code == 201
    vid = rv.json()["id"]

    rlist = await client.get(f"/api/v1/patients/{pid}/vitals")
    assert rlist.status_code == 200
    assert "does not interpret" in rlist.json()["disclaimer"].lower()
    assert len(rlist.json()["items"]) == 1

    rcsv = await client.get(f"/api/v1/patients/{pid}/vitals/export.csv")
    assert rcsv.status_code == 200 and "128.0" in rcsv.text

    assert (await client.delete(f"/api/v1/vitals/{vid}")).status_code == 204

    # 2. Document vault upload (image/PDF), download, and delete
    sample_png = (Path(__file__).resolve().parents[2] / "sample_rx.png").read_bytes()
    rdoc = await client.post(
        f"/api/v1/patients/{pid}/documents",
        data={"title": "HbA1c Lab Report", "doc_type": "lab_report"},
        files={"file": ("lab.png", sample_png, "image/png")},
    )
    assert rdoc.status_code == 201
    doc_id = rdoc.json()["id"]

    rdocs = await client.get(f"/api/v1/patients/{pid}/documents")
    assert rdocs.status_code == 200 and len(rdocs.json()) == 1

    rdl = await client.get(f"/api/v1/documents/{doc_id}/file")
    assert rdl.status_code == 200 and rdl.content.startswith(b"\x89PNG")

    assert (await client.delete(f"/api/v1/documents/{doc_id}")).status_code == 204

    # 3. Duplicate-ingredient notice (Ecosprin + Aspirin share generic 'Aspirin')
    scan = (
        await client.post(
            "/api/v1/scans",
            data={"patient_id": str(pid), "mode": "rules"},
            files={"file": ("rx.png", sample_png, "image/png")},
        )
    ).json()
    await client.post(
        f"/api/v1/scans/{scan['id']}/confirm",
        json={
            "doctor": "Dr. Rao",
            "rx_date": "2026-11-12",
            "medicines": [
                {"name": "Ecosprin", "dose": "75 mg", "times": ["08:00"], "food": "after food", "duration_days": 30},
                {"name": "Aspirin", "dose": "150 mg", "times": ["20:00"], "food": "after food", "duration_days": 30},
            ],
        },
    )
    rdup = await client.get(f"/api/v1/patients/{pid}/duplicates")
    assert rdup.status_code == 200
    assert len(rdup.json()["warnings"]) >= 1
    assert "check with your pharmacist" in rdup.json()["warnings"][0].lower()

    # 4. Doctor-visit PDF report
    rpdf = await client.get(f"/api/v1/patients/{pid}/export?format=pdf")
    assert rpdf.status_code == 200 and rpdf.content.startswith(b"%PDF")
