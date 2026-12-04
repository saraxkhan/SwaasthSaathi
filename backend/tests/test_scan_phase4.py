"""Phase 4 tests: golden-file OCR, 20 varied synthetic images, Hindi timing/digits, dates, catalog & re-parse."""
import io
import random
from pathlib import Path

import pytest
from app.core import extractor, synth
from app.services import medicine_catalog
from PIL import Image, ImageDraw, ImageFilter, ImageFont

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_hindi_timings_and_devanagari_digits():
    raw = "१. Tab Metformin ५०० mg सुबह खाने के बाद x १५ दिन"
    cleaned = extractor.clean_line(raw)
    assert "500" in cleaned
    assert "15 days" in cleaned
    assert "morning" in cleaned
    assert "after food" in cleaned

    p = extractor.parse_prescription("Date: 05/03/2026\n" + raw)
    assert p["date"] == "2026-03-05"
    assert len(p["medicines"]) == 1
    assert p["medicines"][0]["times"] == ["08:00"]
    assert p["medicines"][0]["food"] == "after food"
    assert p["medicines"][0]["duration_days"] == 15


def test_expanded_indian_medicine_catalog_and_duplicate_notice():
    catalog = medicine_catalog.load_catalog()
    assert len(catalog) >= 300
    assert medicine_catalog.resolve_generic("Ecosprin") == "Aspirin"
    assert medicine_catalog.resolve_generic("Glycomet") == "Metformin"
    assert medicine_catalog.resolve_generic("Telma") == "Telmisartan"
    assert medicine_catalog.resolve_generic("Dolo") == "Paracetamol"

    warnings = medicine_catalog.find_duplicate_ingredients(
        [{"name": "Ecosprin 75"}, {"name": "Aspirin"}]
    )
    assert len(warnings) == 1 and "Aspirin" in warnings[0]


def test_golden_sample_prescriptions():
    res1 = extractor.scan_prescription(str(REPO_ROOT / "sample_rx.png"))
    assert len(res1["medicines"]) == 4
    assert res1["date"] == "2026-11-12"

    res2 = extractor.scan_prescription(str(REPO_ROOT / "sample_rx_needs_check.png"))
    assert any(m["needs_check"] for m in res2["medicines"])


def test_twenty_varied_synthetic_images(tmp_path=None):
    import tempfile

    rng = random.Random(42)
    font = ImageFont.truetype(synth.FONTS[0], 30) if synth.FONTS else ImageFont.load_default()
    found_total = 0
    with tempfile.TemporaryDirectory() as td:
        for i in range(20):
            lines, meds = synth.make_prescription(rng, synth.TRAIN_MEDS, n_meds=3)
            img = Image.new("L", (1300, 90 + 58 * len(lines)), 248)
            d = ImageDraw.Draw(img)
            for idx, ln in enumerate(lines):
                d.text((40, 40 + 58 * idx), ln, fill=20, font=font)
            img = img.rotate(rng.uniform(-4.5, 4.5), expand=True, fillcolor=255)
            img = img.filter(ImageFilter.GaussianBlur(rng.uniform(0.0, 0.7)))
            p = Path(td) / f"rx_{i}.png"
            img.convert("RGB").save(p)
            parsed = extractor.scan_prescription(str(p))
            found_total += len(parsed["medicines"])
    # Expect strong extraction across 20 varied rotated/blurred images (60 total meds)
    assert found_total >= 40


@pytest.mark.asyncio
async def test_scan_reparse_image_and_catalog_api(client):
    rc = await client.get("/api/v1/medicines/catalog?q=Glyco")
    assert rc.status_code == 200
    assert any(x["generic"] == "Metformin" for x in rc.json())

    pid = (await client.post("/api/v1/patients", json={"name": "Asha", "age": 58})).json()["id"]
    img_bytes = (REPO_ROOT / "sample_rx.png").read_bytes()
    r_up = await client.post(
        "/api/v1/scans",
        data={"patient_id": str(pid), "mode": "rules"},
        files={"file": ("rx.png", io.BytesIO(img_bytes), "image/png")},
    )
    assert r_up.status_code == 202
    sid = r_up.json()["id"]

    # Stored image available prior to confirm
    assert (await client.get(f"/api/v1/scans/{sid}/image")).status_code == 200

    # Re-parse with hybrid mode
    r_rep = await client.post(f"/api/v1/scans/{sid}/reparse", data={"mode": "hybrid"})
    assert r_rep.status_code == 200 and r_rep.json()["mode"] == "hybrid"

    # Scan history lists job
    r_hist = await client.get(f"/api/v1/patients/{pid}/scans")
    assert r_hist.status_code == 200 and len(r_hist.json()) == 1
