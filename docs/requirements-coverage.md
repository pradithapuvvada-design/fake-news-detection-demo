# Requirements coverage

Status of each SRS v0.3 requirement in this repository. "Tests" are in `backend/tests/`.

| ID | Status | Where | Tests |
|---|---|---|---|
| FR-001 JWT login | Done | `api/auth.py`, `core/security.py` | test_auth |
| FR-002 text / headline / URL input | Done | `api/analyze.py`, `schemas/analysis.py` | test_analyze, test_url_flow |
| FR-003 scrape URL | Done (newspaper3k, BeautifulSoup fallback) | `services/scraper.py` | test_url_flow (mocked; real sites not tested) |
| FR-004 verdict + confidence | Done | `ml/pipeline.py`, `ml/ensemble.py` | test_analyze |
| FR-005 highlighted words | Done (exact linear explanation for the baseline; SHAP for RoBERTa, untested) | `ml/classifier.py` | test_ml |
| FR-006 roles | Done | `core/deps.py` | test_rbac |
| FR-007 guest limit 5/h | Done (Redis, in-memory fallback) | `core/rate_limit.py` | test_analyze |
| FR-008 password reset, delete account | Done (link goes to the log unless SMTP is set) | `api/auth.py` | test_auth |
| FR-009 input validation, English only | Done | `schemas/analysis.py`, `services/language.py` | test_analyze, test_ml |
| FR-010 SSRF + robots.txt | Done (DNS rebinding not fully covered) | `services/url_safety.py`, `services/scraper.py` | test_url_flow |
| FR-011 ensemble + UNCERTAIN | Done | `ml/ensemble.py` | test_analyze |
| FR-012 long text chunking | Done (`chunk_words` helper, RoBERTa token windows) | `ml/classifier.py` | test_ml |
| FR-013 linguistic indicators | Done (rule/lexicon based) | `services/linguistic.py` | test_ml |
| FR-014 domain reputation | Done (WHOIS not tested against live servers) | `services/domain_reputation.py` | test_ml, test_workflows |
| FR-015 async jobs + progress | Done (Celery, WebSocket, polling fallback) | `workers/`, `api/analyze.py` | test_analyze |
| FR-016 result cache | Done (24 h, stored in PostgreSQL rather than Redis) | `services/jobs.py` | test_analyze |
| FR-017 history | Done | `api/history.py` | test_workflows |
| FR-018 PDF report | Done (reportlab) | `services/report_pdf.py` | test_workflows |
| FR-019 feedback | Done | `api/feedback.py` | test_workflows |
| FR-020 delete history | Done | `api/history.py` | test_workflows |
| FR-021 review queue | Done | `api/moderation.py` | test_workflows |
| FR-022 override + audit log | Done | `api/moderation.py` | test_workflows |
| FR-023 dataset export | Done | `api/moderation.py` | test_workflows |
| FR-024 domain lists | Done | `api/domains.py` | test_workflows |
| FR-025 ClaimReview (optional) | **Not built** | | |
| NFR-P (latency) | **Not measured** with real models; measure after training (TBD-02) | | |
| NFR-ML-01 F1 >= 0.85 | **Not measured**; needs WELFake training | `ml/train_baseline.py` | |
| NFR-S-01..04 | Done (bcrypt, JWT with refresh, rate limits, SSRF guard, env secrets). HTTPS is for the deployment layer. | | test_auth, test_url_flow |
| NFR-R-02 degrade gracefully | Done | `ml/pipeline.py`, `services/domain_reputation.py` | test_workflows |
| NFR-U-01 WCAG AA | Designed for it (labels, focus, non-colour cues); not audited | `frontend/` | manual |
| NFR-M-01 70% coverage | Not measured | | run `pytest --cov` |
| NFR-PT-01 `docker compose up` | Written; **not run here** (no Docker in the build environment) | `docker-compose.yml` | |
| NFR-PR-01 retention | Done (guest data 24 h via hourly Celery beat task) | `services/jobs.py` | test_workflows |
