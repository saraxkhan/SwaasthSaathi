# Contributing to SwasthSaathi

Thank you for helping improve SwasthSaathi!

## Ground Rules
1. **No medical advice:** Never add diagnosis, treatment changes, dosage suggestions, or pharmacy ordering/payment features.
2. **Keep core tests passing:** Run `python tests.py`, `pytest backend/tests`, `cd web && npm test`, and `cd web && npm run check:i18n` before opening a PR.
3. **Preserve i18n parity:** Every new UI label must exist in both `web/src/i18n/en.json` and `web/src/i18n/hi.json`.
4. **Accessibility:** Minimum 48 px touch targets, keyboard focus visibility, semantic HTML, and non-colour-only status indicators.

## Local Setup
```bash
pip install -r requirements-dev.txt
cd web && npm install
```
See `Makefile` (`make dev`, `make test`, `make lint`, `make build`) for common workflows.
