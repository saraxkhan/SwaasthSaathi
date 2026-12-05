# AGENTS.md — SwasthSaathi Rules for Coding Agents

1. **Safety wording:** Every screen that shows medicines carries the disclaimer: `"SwasthSaathi organises your records and reminders. It does not give medical advice. Confirm with your doctor or pharmacist."` (Hindi version too.)
2. **Human-in-the-loop OCR:** Extracted data is never saved silently. The user reviews and can edit every field. Low-confidence/unknown medicines are visibly flagged (`needs_check`).
3. **Keep the Python core.** Reuse `extractor.py`, `line_classifier.py`, `ner_tagger.py`, `risk.py`, `reminders.py`, `notifier.py`, `db.py` logic. Refactor into a package only if all tests stay green.
4. **Tests are law.** `python tests.py` (or pytest equivalent) must pass at the end of every phase. Add tests for every new module.
5. **No fake data in production paths.** Seed/demo data only via `seed_demo.py` / a `--demo` flag.
6. **Privacy by default.** Health data is sensitive (India DPDP Act 2023 principles): data minimisation, explicit consent, user can export and delete all their data, no third-party analytics/trackers, no logging of medicine names or OCR text at INFO level.
7. **Secrets** only via environment variables; provide `.env.example`; never commit `.env`, `*.db`, uploaded images or `outbox.log`.
8. **Small commits**, one per phase minimum, conventional messages.
9. **Document decisions** in `DECISIONS.md` (assumption, alternatives, why).
10. **Accessibility is a feature**, not a polish item: semantic HTML, labels, focus states, >= 48 px touch targets, WCAG AA contrast, screen-reader friendly, respects `prefers-reduced-motion` and `prefers-color-scheme`.
11. **Do not over-engineer.** Prefer boring, well-known libraries. No microservices.
