# UrbanPulse AI 🏙️⚡
> **A Multi-Modal, Explainable Civic Grievance Triage, Multi-Gate Image Verification, Geospatial Deduplication, and Municipal Decision-Support Platform**

[![Live Demo](https://img.shields.io/badge/GitHub%20Pages-Live%20Demo-2ea44f?style=flat&logo=github)](https://sinister0709.github.io/UrbanPulse/)
[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)](https://python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688?style=flat&logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com)
[![React](https://img.shields.io/badge/React-18.3+-61DAFB?style=flat&logo=react&logoColor=black)](https://react.dev)
[![Vite](https://img.shields.io/badge/Vite-5.3+-646CFF?style=flat&logo=vite&logoColor=white)](https://vitejs.dev)
[![PostGIS](https://img.shields.io/badge/PostGIS-3.4+-336791?style=flat&logo=postgresql&logoColor=white)](https://postgis.net)
[![Pytest](https://img.shields.io/badge/Backend%20Tests-50%20Passed-brightgreen?style=flat&logo=pytest&logoColor=white)](https://pytest.org)
[![Vitest](https://img.shields.io/badge/Frontend%20Tests-18%20Passed-brightgreen?style=flat&logo=vitest&logoColor=white)](https://vitest.dev)

---

## 🌐 Live Demo on GitHub Pages

The frontend portal is configured for automatic static deployment to **GitHub Pages** via [deploy.yml](.github/workflows/deploy.yml):

- **Live URL:** **https://sinister0709.github.io/UrbanPulse/**
- **Browser Demo Mode:** Automatically activates when hosted on `*.github.io` (or built with `VITE_USE_MOCK=true`), connecting **Citizen Portal** and **Admin Operations Center** via shared browser storage (`localStorage`) + live cross-tab sync (`BroadcastChannel` / `storage` events) with per-tab session isolation (`sessionStorage`).
- **GitHub Pages Demo Navigation & Sign-In:**
  - Use the 1-click **Citizen Portal** / **Admin Portal** quick-access buttons on `/login` or the **Switch to Admin / Switch to Citizen** button in the sidebar to move seamlessly between portals—complaints submitted in Citizen Portal immediately appear in Admin Overview, Queue, Map, Alerts, and Analytics, and Admin updates reflect live in Citizen Track.
  - Or sign in manually with any non-admin email for Citizen, `admin@...` (clicking **Login as admin**) for Administrator, or `dep@...` for Department.
- **One-Time GitHub Repository Setup:** Under **Settings → Pages → Build and deployment → Source**, ensure **GitHub Actions** is selected. Pushing to `main` automatically builds and deploys `frontend/dist` (with `GITHUB_PAGES=true`, `VITE_USE_MOCK=true`, and SPA `404.html` fallback).

---

## 📌 Abstract & Overview

**UrbanPulse AI** is an explainable civic grievance triage and decision-support web platform built to resolve systemic operational bottlenecks in municipal governance.

Municipal portals receive high volumes of unstructured free-text complaints across diverse civic issues (road potholes, garbage accumulation, streetlight/electrical hazards, water leakages, and stormwater flooding). UrbanPulse AI addresses:
1. **Unprioritized Backlogs:** Surface critical safety hazards first using a transparent, inspectable scoring formula.
2. **Duplicate Load Inflation:** Cluster nearby duplicate reports spatially and semantically so officials act on unique incidents.
3. **Photo Spoofing & Low-Quality Evidence:** Filter out photos of phone/laptop screens, blurry images, and reused duplicates before live evidence contributes to priority scoring.
4. **Black-Box AI Skepticism & Latency Outages:** Provide structured AI explanations, diagnostic camera rejection feedback, human-in-the-loop overrides, and immediate `201 Created` ingestion before asynchronous background enrichment completes.

---

## 🚀 Key Features by Track

* **Fault-Tolerant Ingestion & DPDP Compliance:** Immediate `201 Created` HTTP acknowledgment (`report_id`: `rpt_...`), mandatory explicit citizen `consent=true`, JWT RBAC (`Citizen`, `Admin`, `Department`), and up to `30 MB` per image upload.
* **Track A — Local Fine-Tuned Category Classifier + RAG Separation:**
  * Category classification (`POST /api/analyze/category` and pipeline step) uses the fine-tuned Ollama model **`urbanpulse-classifier`** (Q8_0 GGUF Llama-3.2-3B) over Ollama's OpenAI-compatible HTTP endpoint (`http://localhost:11434/v1`) with JSON mode and keyword fallback.
  * RAG SOP Action Brief generation (`POST /api/incidents/{id}/action-brief`) runs on **`llama3.2:3b`** (`RAG_LLM_MODEL`) retrieved with ChromaDB / municipal SOP context.
* **Track B — Text-Only Severity Model v2:**
  * Word TF-IDF (1–2 n-grams) + Character `char_wb` TF-IDF (3–5 n-grams) + balanced Logistic Regression (`models/severity_pipeline_v2.joblib`, `models/model_metadata_v2.json`), predicting `Low`, `Medium`, `High`, or `Critical` with zero image or category leakage.
* **Track C — Updated Multi-Gate Vision Verification (`other_tracks/track_c_updated`):**
  * **Gate 1 (Authenticity):** Stock COCO **`yolo11m.pt`** detection (`screen_capture_detected`, `indoor_non_civic_object`, `closeup_person_in_frame`), custom trained **`spoof_cls.pt`** (`yolo11n-cls`, 224px) real-vs-spoof classifier, backlit screen rectangle & letterbox bezel strip detectors, native `512x512` Hanning-window 2D FFT moiré check, rectangular bezel contour detection, Haar frontal face guard (when supported by the installed OpenCV build), and EXIF editing-software checks.
  * **Gate 2 & 2b (Quality & Visibility):** `4x4` patch Laplacian sharpness (`>= 35.0`), resolution (`min 360px`), brightness/contrast checks, and minimum incident bbox area (`>= 1%`).
  * **Gate 3 & 4 (YOLO `track_c_v2_1` `yolo11s @ 640px` + TTA):** Verifies `pothole`, `litter`, `streetlight`, `water_leak`, and `flooding` detections (`Visual Match`, `Mismatch`, `Inconclusive`).
  * **Gate 5 (Integrity):** `64-bit` perceptual dHash near-duplicate detection (`Hamming <= 5`, persisted in `image_evidence.image_hash`) and `24h` EXIF timestamp freshness validation.
* **Track D — Dual-Mode Citizen Portal & Admin Command Center:**
  * **Citizen Scenario A (`Yes, I am present here`):** Locked live GPS, WebRTC camera capture, asynchronous LLM classification, and structured Track C rejection diagnostics (showing LLM category, YOLO detections, and blur/authenticity pass/fail checks).
  * **Citizen Scenario B (`No, I am not present`):** Map search/pinning and optional gallery uploads up to `30 MB` with perceptual duplicate hashing.
  * **Admin Operations Center:** Priority queue sorting, duplicate triage (`Confirm duplicate` / `Reject & split` with recalculated priorities), category override auto-matching nearby active incidents (`<= 250m`), internal admin shift-handoff notes, Leaflet GIS map, hotspot analytics, and RAG SOP action briefs.
* **Track F — Geospatial Deduplication & Dual Priority Scoring:**
  * Standard / absent reports:
    $$P = 0.40S + 0.20R + 0.15T + 0.15L + 0.10E$$
  * Present live-camera verified reports (`scoring_weight = 0.05`):
    $$P = 0.39S + 0.20R + 0.13T + 0.13L + 0.10E + 0.05I$$
  * Spatial + S-BERT (`all-MiniLM-L6-v2`) duplicate clustering, GeoJSON school/hospital landmark `L`-factor escalation, dynamic time-open (`T`) recalculation, and DBSCAN hotspot clustering.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    subgraph Clients["Presentation Layer (React 18 + Vite)"]
        CP["Citizen Portal (Scenario A Camera / Scenario B Pin)"]
        AD["Admin Operations Center (Queue, Triage, Override)"]
        GIS["Leaflet GIS Map & Hotspot Analytics"]
    end

    subgraph Gateway["Gateway & Storage Tier (FastAPI + PostGIS / SQLite)"]
        AUTH["JWT RBAC & Password Hashing"]
        INGEST["Multipart Ingestion + Image Hash"]
        EV["/api/evidence/analyze (Gates 1-5)"]
        SYNC_DB[("PostGIS / SQLite DB")]
    end

    subgraph AsyncWorker["AI & Triage Services"]
        BG["Background Pipeline Orchestrator"]
        A["Track A: urbanpulse-classifier (Ollama)"]
        B["Track B: TF-IDF + LogisticRegression v2"]
        C["Track C: yolo11m + spoof_cls + track_c_v2_1"]
        F1["Track F: S-BERT + Spatial Deduplication"]
        F2["Track F: Dual-Mode Priority Engine"]
        F4["Track F: ChromaDB + llama3.2:3b RAG Briefs"]
    end

    CP -->|"1. Live Evidence Pre-Check"| EV
    EV --> C
    CP -->|"2. Submit Complaint (GPS, text, photo, consent)"| INGEST
    INGEST -->|"3. Immediate Persist + 201 Created ACK"| SYNC_DB
    INGEST -->|"4. Trigger Background Pipeline"| BG
    BG --> A & B & C & F1
    A & B & C & F1 --> F2
    F2 -->|"Update Incident & Audit Trail"| SYNC_DB
    F4 -->|"Generate SOP Brief"| AD
    SYNC_DB --> AD & GIS
```

---

## 📁 Repository Structure

```text
URBANPULSE/
├── .github/workflows/
│   └── deploy.yml                   # GitHub Actions workflow for GitHub Pages (main)
├── Backend/                         # FastAPI REST API, ORM models & AI services
│   ├── app/
│   │   ├── api/                     # auth, complaints, config, analyze, evidence, incidents, analytics
│   │   ├── core/                    # security, rbac, upload_validation, shared_config
│   │   ├── db/                      # session, init_db
│   │   ├── models/                  # SQLAlchemy ORM models (Report, Incident, ImageEvidence, etc.)
│   │   ├── schemas/                 # Pydantic request/response schemas
│   │   ├── services/                # pipeline, llm_client, ml_severity, image_gates, yolo_evidence, location_risk, rag_service
│   │   └── main.py                  # FastAPI entrypoint & static uploads mount
│   ├── tests/                       # 50 automated Pytest unit & integration tests
│   ├── Dockerfile                   # Containerized backend packaging
│   ├── docker-compose.yml           # Docker stack with PostgreSQL/PostGIS
│   └── requirements.txt             # Python dependencies
├── frontend/                        # React 18 + Vite + Tailwind + Vitest web application
│   ├── src/
│   │   ├── api/client.ts            # Live HTTP client + GitHub Pages localStorage mock mode
│   │   ├── components/              # Actions, LocationSearch, Logo, MapView, Notifications, Shell, ui
│   │   ├── context/Auth.tsx         # Role-aware auth state
│   │   ├── pages/                   # Login, Submit, Track, Overview, Queue, Detail, Alerts, Analytics + Vitest specs
│   │   └── types/urbanpulse.ts      # Shared TypeScript interfaces & priority factor weights
│   └── vite.config.ts               # GitHub Pages base (/UrbanPulse/) & local dev proxy
├── models/                          # Track B v2 severity joblib pipeline & metadata
├── other_tracks/                    # Modular track trees (TrackA, track_b, track_c_updated, track_d, TrackF, Model)
├── PDF/                             # Deliverables & full-stack deployment guide PDFs
├── .env.example                     # Root environment variable template
├── .gitignore                       # Excludes .venv, node_modules, dist, .env, *.db, *.pt, *.gguf, runtime uploads
└── README.md                        # Project documentation
```

---

## ⚡ Local Full-Stack Setup

### 1. Prerequisites
* **Python:** 3.11+
* **Node.js:** 18+ (20 LTS recommended)
* **Ollama:** Local runtime (`http://localhost:11434/v1`) with `urbanpulse-classifier` and `llama3.2:3b` (optional; heuristic fallback activates if unavailable).
* **Model Weights (Local Only):** Because `.pt` and `.gguf` files exceed GitHub limits and are excluded by `.gitignore`, ensure local runs have:
  * `other_tracks/track_c_updated/weights/best.pt` (`track_c_v2_1`) and `spoof_cls.pt`
  * `Backend/yolo11m.pt` (auto-downloaded by Ultralytics on first online run)
  * Ollama model registration from `other_tracks/Model/urbanpulse-llama-gguf/Modelfile`

### 2. Backend Setup (`Backend/`)
```bash
cd Backend
python -m venv .venv

# Windows:
.venv\Scripts\activate
# Linux/macOS:
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env

python init_database.py
python seed_users.py

uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
```
* Swagger API Docs: `http://127.0.0.1:8080/docs`

### 3. Frontend Setup (`frontend/`)
```bash
cd frontend
npm install

# Local full-stack dev server (proxies /api and /uploads to 127.0.0.1:8080):
npm run dev

# Production build matching GitHub Pages deployment:
GITHUB_PAGES=true VITE_USE_MOCK=true npm run build
```
* Citizen Portal: `http://localhost:5173/`
* Citizen Tracker: `http://localhost:5173/track`
* Admin Dashboard: `http://localhost:5173/admin`

---

## 🧪 Testing & Verification

### Backend Automated Suite (Pytest)
```bash
# Track C multi-gate vision, Phase 2 workflows, and cross-track integration (30 tests):
Backend/.venv/Scripts/pytest.exe Backend/tests/test_track_c_updated.py Backend/tests/test_phase2_workflows.py Backend/tests/test_integrated_tracks.py -v

# Core auth, ingestion, and Stage E2 pipeline suites (20 tests):
Backend/.venv/Scripts/pytest.exe Backend/tests/test_auth.py Backend/tests/test_complaints.py Backend/tests/test_stage_e2.py -v
```
* **Observed Totals:** `30 passed` + `20 passed` = **`50 passed`** (`0 failed`).

### Frontend Automated Suite (Vitest + TypeScript)
```bash
npm --prefix frontend test
npx --prefix frontend tsc -p frontend/tsconfig.json --noEmit
```
* **Observed Totals:** **`18 passed`** across [Submit.test.tsx](frontend/src/pages/Submit.test.tsx) (`12`), [AdminAndTrackUI.test.tsx](frontend/src/pages/AdminAndTrackUI.test.tsx) (`5`), and [mockSyncIntegration.test.ts](frontend/src/api/mockSyncIntegration.test.ts) (`1`), plus clean `tsc --noEmit` and Vite production builds.

---

## 👥 Academic & Team Information

* **Institution:** School of Computer Science Engineering and Technology, **Bennett University (The Times Group)**
* **Course:** CSET400C — Capstone Project (Session: 2026-27)
* **Faculty Mentor:** **Dr. Indrajeet Gupta**
* **Project Team Members:**
  * **Kapil Kumar Bhitoria** — `E23CSEU1552`
  * **Ayush Mishra** — `E23CSEU1559`
  * **Animay Jha** — `E23CSEU1517`

---

## 📄 License
This project is licensed under the MIT License.
