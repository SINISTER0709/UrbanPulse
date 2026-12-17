import os
import sys
from PIL import Image as PILImage
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch, cm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    Image as RLImage, PageBreak, KeepTogether, HRFlowable
)
from reportlab.pdfgen import canvas

# Output directory and file
OUTPUT_DIR = r"C:\vs\URBANPULSE\PDF"
os.makedirs(OUTPUT_DIR, exist_ok=True)
PDF_PATH = os.path.join(OUTPUT_DIR, "UrbanPulse_AI_Evaluation_Deliverables.pdf")

# User uploaded screenshots directory
IMG_DIR = r"C:\Users\SINIS\.gemini\antigravity\brain\08b1a15f-7cca-4bc9-9975-d1bd5c8e0b1b\.user_uploaded"

# Color Palette (Strict Black Typography, Classic Monochrome Print Format)
PRIMARY_COLOR = colors.black
SECONDARY_COLOR = colors.black
BRAND_BLUE = colors.black
BRAND_LIGHT = colors.white
ACCENT_RED = colors.black
ACCENT_GREEN = colors.black
ACCENT_AMBER = colors.black
TEXT_DARK = colors.black
TEXT_MUTED = colors.black
BG_LIGHT = colors.white
BORDER_COLOR = colors.black
HEADER_BG = colors.white

class NumberedCanvas(canvas.Canvas):
    """
    Two-pass canvas to dynamically compute total pages and draw consistent
    running headers and footers on all pages except the cover page.
    """
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_page_decorations(num_pages)
            canvas.Canvas.showPage(self)
        canvas.Canvas.save(self)

    def draw_page_decorations(self, page_count):
        self.saveState()
        self.setFillColor(colors.black)
        self.setStrokeColor(colors.black)
        self.setLineWidth(0.5)

        if self._pageNumber > 1:
            self.setFont("Helvetica", 10)
            self.drawString(36, 812, "UrbanPulse AI — Comprehensive Capstone Evaluation Deliverables")
            self.drawRightString(559, 812, "Bennett University | CSET400C")
            self.line(36, 806, 559, 806)

        # Running Footer on all pages (matching Milestone 2 format)
        self.line(36, 44, 559, 44)
        self.setFont("Helvetica", 10)
        self.drawString(36, 30, "UrbanPulse AI — Comprehensive Capstone Evaluation Deliverables (Bennett University | CSET400C)")
        self.drawRightString(559, 30, f"Page {self._pageNumber}")
        self.restoreState()


def get_custom_styles():
    base = getSampleStyleSheet()
    styles = {}

    styles['CoverPre'] = ParagraphStyle(
        'CoverPre',
        parent=base['Normal'],
        fontName='Helvetica-Bold',
        fontSize=11,
        leading=14,
        textColor=colors.black,
        alignment=1,
        spaceAfter=3
    )

    styles['CoverInstitution'] = ParagraphStyle(
        'CoverInstitution',
        parent=base['Normal'],
        fontName='Helvetica-Bold',
        fontSize=12,
        leading=15,
        textColor=colors.black,
        alignment=1,
        spaceAfter=3
    )

    styles['CoverDept'] = ParagraphStyle(
        'CoverDept',
        parent=base['Normal'],
        fontName='Helvetica',
        fontSize=10.5,
        leading=14,
        textColor=colors.black,
        alignment=1,
        spaceAfter=10
    )

    styles['CoverTitle'] = ParagraphStyle(
        'CoverTitle',
        parent=base['Title'],
        fontName='Helvetica-Bold',
        fontSize=13,
        leading=16,
        textColor=colors.black,
        alignment=1,
        spaceAfter=4
    )

    styles['CoverSub'] = ParagraphStyle(
        'CoverSub',
        parent=base['Normal'],
        fontName='Helvetica-Bold',
        fontSize=11,
        leading=14,
        textColor=colors.black,
        alignment=1,
        spaceAfter=14
    )

    styles['CoverBox'] = ParagraphStyle(
        'CoverBox',
        parent=base['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=13,
        textColor=colors.black,
        alignment=1
    )

    styles['H1'] = ParagraphStyle(
        'H1',
        parent=base['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=13,
        leading=16,
        textColor=colors.black,
        spaceBefore=12,
        spaceAfter=6,
        keepWithNext=True
    )

    styles['H2'] = ParagraphStyle(
        'H2',
        parent=base['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=11.5,
        leading=14.5,
        textColor=colors.black,
        spaceBefore=9,
        spaceAfter=4,
        keepWithNext=True
    )

    styles['H3'] = ParagraphStyle(
        'H3',
        parent=base['Heading3'],
        fontName='Helvetica-Bold',
        fontSize=10.5,
        leading=13.5,
        textColor=colors.black,
        spaceBefore=6,
        spaceAfter=3,
        keepWithNext=True
    )

    styles['Body'] = ParagraphStyle(
        'Body',
        parent=base['BodyText'],
        fontName='Helvetica',
        fontSize=10.5,
        leading=13.5,
        textColor=colors.black,
        spaceAfter=5
    )

    styles['BodyBold'] = ParagraphStyle(
        'BodyBold',
        parent=styles['Body'],
        fontName='Helvetica-Bold',
        textColor=colors.black
    )

    styles['Bullet'] = ParagraphStyle(
        'Bullet',
        parent=styles['Body'],
        leftIndent=12,
        firstLineIndent=-8,
        spaceAfter=3
    )

    styles['Callout'] = ParagraphStyle(
        'Callout',
        parent=styles['Body'],
        fontName='Helvetica',
        fontSize=10,
        leading=13,
        textColor=colors.black
    )

    styles['TableHeader'] = ParagraphStyle(
        'TableHeader',
        parent=base['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10,
        leading=12.5,
        textColor=colors.black,
        alignment=0
    )

    styles['TableCell'] = ParagraphStyle(
        'TableCell',
        parent=base['Normal'],
        fontName='Helvetica',
        fontSize=10,
        leading=12.5,
        textColor=colors.black,
        alignment=0
    )

    styles['TableCellBold'] = ParagraphStyle(
        'TableCellBold',
        parent=styles['TableCell'],
        fontName='Helvetica-Bold',
        textColor=colors.black
    )

    styles['TableCellCode'] = ParagraphStyle(
        'TableCellCode',
        parent=styles['TableCell'],
        fontName='Courier',
        fontSize=10,
        leading=12.5,
        textColor=colors.black
    )

    styles['Caption'] = ParagraphStyle(
        'Caption',
        parent=base['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10,
        leading=13,
        textColor=colors.black,
        alignment=1,
        spaceBefore=4,
        spaceAfter=8
    )

    return styles


def fit_image(filename, max_width=510, max_height=260):
    full_path = os.path.join(IMG_DIR, filename)
    if not os.path.exists(full_path):
        return Paragraph(f"[Image Missing: {filename}]", getSampleStyleSheet()['Normal'])
    with PILImage.open(full_path) as img:
        w, h = img.size
        aspect = float(h) / float(w)
        target_w = max_width
        target_h = target_w * aspect
        if target_h > max_height:
            target_h = max_height
            target_w = target_h / aspect
        return RLImage(full_path, width=target_w, height=target_h)


def create_callout_box(title, text, styles, border_color=BRAND_BLUE, bg_color=BRAND_LIGHT):
    content = [
        Paragraph(f"<b>{title}</b>", styles['H3']),
        Paragraph(text, styles['Callout'])
    ]
    box = Table([[content]], colWidths=[520])
    box.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), bg_color),
        ('BOX', (0,0), (-1,-1), 1, border_color),
        ('LEFTPADDING', (0,0), (-1,-1), 12),
        ('RIGHTPADDING', (0,0), (-1,-1), 12),
        ('TOPPADDING', (0,0), (-1,-1), 8),
        ('BOTTOMPADDING', (0,0), (-1,-1), 8),
    ]))
    return box


def build_pdf():
    doc = SimpleDocTemplate(
        PDF_PATH,
        pagesize=A4,
        leftMargin=36,
        rightMargin=36,
        topMargin=54,
        bottomMargin=54
    )

    styles = get_custom_styles()
    story = []

    # ==========================================
    # MILESTONE 2 FORMAT PAGE 1 HEADER & FR1-FR13
    # ==========================================
    story.append(Paragraph("BENNETT UNIVERSITY &middot; THE TIMES GROUP", styles['CoverInstitution']))
    story.append(Paragraph(
        "School of Computer Science Engineering and Technology &mdash; Course Code: CSET400C | Capstone Project (Session: 2026&ndash;27)",
        styles['CoverDept']
    ))
    story.append(Paragraph("URBANPULSE AI", styles['CoverTitle']))
    story.append(Paragraph(
        "A Multi-Modal, Explainable Civic Grievance Triage, Geospatial Deduplication, and Municipal Decision-Support "
        "Platform &mdash; Comprehensive Capstone Evaluation Report &amp; Technical Deliverables",
        styles['CoverSub']
    ))
    story.append(Spacer(1, 6))

    story.append(Paragraph("1.1 Functional Requirements Matrix (FR1 &ndash; FR13)", styles['H2']))
    fr_data = [
        [Paragraph("<b>Req ID</b>", styles['TableHeader']), Paragraph("<b>Functional Specification</b>", styles['TableHeader']), Paragraph("<b>Status</b>", styles['TableHeader'])],
        [Paragraph("<b>FR1</b>", styles['TableCellBold']), Paragraph("Citizen registration, authentication (JWT), and complaint submission with free text, map pin, and presence-aware photographic evidence.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
        [Paragraph("<b>FR2</b>", styles['TableCellBold']), Paragraph("Instant timestamping, initial status assignment (<code>received_pending_ai</code>), and immediate 201 ACK independent of AI execution.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
        [Paragraph("<b>FR3</b>", styles['TableCellBold']), Paragraph("Few-shot LLM classification (Groq Llama 3.1 8B / Ollama) of complaints into one of the 6 locked Day-0 categories with automatic department mapping.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
        [Paragraph("<b>FR4</b>", styles['TableCellBold']), Paragraph("Independent text-based severity prediction (Low, Medium, High, Critical) using TF-IDF + Calibrated Logistic Regression (v2) without visual leakage.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
        [Paragraph("<b>FR5</b>", styles['TableCellBold']), Paragraph("Geospatial & semantic duplicate detection (PostGIS radius + Sentence Transformers) linking matching complaints to parent incidents.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
        [Paragraph("<b>FR6</b>", styles['TableCellBold']), Paragraph("Human-in-the-loop duplicate triage modal allowing administrators to confirm or reject/split suggested matches with audit logging.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
        [Paragraph("<b>FR7</b>", styles['TableCellBold']), Paragraph("Explainable 5-Factor priority score calculation (0–100 scale) with fully accessible mathematical factor breakdown.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
        [Paragraph("<b>FR8</b>", styles['TableCellBold']), Paragraph("Unconditional Urgent Review Flag triggering for critical school/hospital proximity or safety hazards regardless of score.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
        [Paragraph("<b>FR9</b>", styles['TableCellBold']), Paragraph("Presence-aware 5-Gate YOLO11 image verification (Authenticity, Quality, YOLO11s/m Detection, Min-Size, dHash Integrity) returning Accept/Retry/Flag and Visual Match/Mismatch/Inconclusive.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
        [Paragraph("<b>FR10</b>", styles['TableCellBold']), Paragraph("Spatial density hotspot clustering using DBSCAN on distinct deduplicated incidents, exposed via interactive GIS maps.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
        [Paragraph("<b>FR11</b>", styles['TableCellBold']), Paragraph("Admin Operations Center with active queue separation, manual override controls, department assignment, and status updates.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
        [Paragraph("<b>FR12</b>", styles['TableCellBold']), Paragraph("Retrieval-Augmented Generation (RAG) of advisory SOP action briefs citing municipal road, sanitation, electrical, water, and drainage guidelines.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
        [Paragraph("<b>FR13</b>", styles['TableCellBold']), Paragraph("Stateless Role-Based Access Control (RBAC) separating Citizen, Department Staff, and Municipal Administrator endpoints.", styles['TableCell']), Paragraph("Verified", styles['TableCellBold'])],
    ]
    fr_table = Table(fr_data, colWidths=[50, 395, 75], repeatRows=1)
    fr_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), HEADER_BG),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('INNERGRID', (0,0), (-1,-1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 5),
        ('RIGHTPADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(fr_table)

    story.append(PageBreak())

    # ==========================================
    # DELIVERABLE 2: SYSTEM ARCHITECTURE & DESIGN
    # ==========================================
    story.append(Paragraph("2. System Architecture and Design", styles['H1']))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=8))

    story.append(Paragraph("2.1 High-Level Multi-Tier Architecture", styles['H2']))
    story.append(Paragraph(
        "UrbanPulse AI is organized as a decoupled, multi-tiered enterprise web platform. The architecture separates "
        "user-facing interactive components, API routing and authentication, asynchronous machine learning workers, and persistent "
        "relational and spatial databases.",
        styles['Body']
    ))

    arch_diag = [
        [Paragraph("<b>Tier</b>", styles['TableHeader']), Paragraph("<b>Subsystems & Architectural Components</b>", styles['TableHeader']), Paragraph("<b>Key Responsibilities & Technologies</b>", styles['TableHeader'])],
        [
            Paragraph("<b>Presentation Tier</b>", styles['TableCellBold']),
            Paragraph("• Citizen Portal (Presence-Aware Mobile Web)<br/>• Admin Operations Center<br/>• Interactive GIS Map (React-Leaflet)<br/>• Live Cloud & Connected Demo Deployments", styles['TableCell']),
            Paragraph("React 18, Vite, Tailwind CSS, React-Leaflet, Recharts. Hosted live on Netlify (<code>urbanpulse-x4g2.netlify.app</code>) + connected GitHub Pages demo (<code>BroadcastChannel</code> + <code>sessionStorage</code>).", styles['TableCell'])
        ],
        [
            Paragraph("<b>Gateway & Security Tier</b>", styles['TableCellBold']),
            Paragraph("• FastAPI Application Server<br/>• Stateless JWT Authentication<br/>• Role-Based Access Control (RBAC)<br/>• Multipart Ingestion Endpoint", styles['TableCell']),
            Paragraph("Python FastAPI, Uvicorn, Python-Jose, Passlib (bcrypt). Input validation via Pydantic, DPDP consent enforcement, sub-second ACK.", styles['TableCell'])
        ],
        [
            Paragraph("<b>Orchestration & Background Tier</b>", styles['TableCellBold']),
            Paragraph("• FastAPI BackgroundTasks Worker<br/>• Pipeline Orchestrator (Stage E2)<br/>• Per-Step Error Isolation<br/>• Admin Audit Logger", styles['TableCell']),
            Paragraph("Non-blocking pipeline execution. Sequentially triggers LLM classification, ML severity, duplicate matching, priority scoring, and SOP generation.", styles['TableCell'])
        ],
        [
            Paragraph("<b>AI & Analytical Engines</b>", styles['TableCellBold']),
            Paragraph("• Track A: Llama 3.1 8B Instant / Ollama<br/>• Track B: TF-IDF + Calibrated LogReg (v2)<br/>• Track C: 5-Gate YOLO11s/m + Spoof Cls<br/>• Track F: S-BERT + DBSCAN + SOP RAG", styles['TableCell']),
            Paragraph("OpenAI SDK (Groq Cloud / Ollama), Joblib v2 pipeline, Ultralytics YOLO11 (CPU PyTorch), FFT moire & dHash gates, Sentence Transformers (all-MiniLM-L6-v2).", styles['TableCell'])
        ],
        [
            Paragraph("<b>Persistence & Cloud Tier</b>", styles['TableCellBold']),
            Paragraph("• PostgreSQL + PostGIS 3.2 (ARM64)<br/>• Spatial GIST Indexing (4326)<br/>• OCI Always Free VM (2 OCPU, 12 GB)<br/>• Caddy Auto-HTTPS + UptimeRobot", styles['TableCell']),
            Paragraph("SQLAlchemy ORM, GeoAlchemy2 (<code>ST_DWithin</code>), 12-table schema (with <code>presence_mode</code> & <code>image_hash</code>), <code>systemd</code> service at <code>130-210-1-206.sslip.io</code>.", styles['TableCell'])
        ],
    ]
    arch_table = Table(arch_diag, colWidths=[100, 200, 220])
    arch_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), HEADER_BG),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('INNERGRID', (0,0), (-1,-1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(arch_table)
    story.append(Spacer(1, 8))

    story.append(Paragraph("2.2 Data Flow Diagrams (DFD Level 0 & Level 1)", styles['H2']))
    story.append(Paragraph(
        "<b>DFD Level 0 (Context Diagram):</b> External entities (Citizen Complainant, Municipal Administrator, Department Staff) "
        "interact with the boundary of the UrbanPulse AI System. Citizens transmit raw grievance text, coordinates, and optional photos; "
        "the system issues instant report confirmations and status updates. Administrators transmit triage overrides, duplicate confirmations, "
        "and status updates; the system outputs ranked incidents, 5-factor breakdowns, GIS hotspot layers, and RAG action briefs.",
        styles['Body']
    ))

    story.append(Paragraph(
        "<b>DFD Level 1 (Decomposed Functional Processes):</b><br/>"
        "• <b>Process 1.0 (Authenticate & Ingest):</b> Validates citizen JWT, records explicit DPDP consent, persists raw report to DB, emits immediate 201 ACK.<br/>"
        "• <b>Process 2.0 (Classify & Predict):</b> Asynchronously prompts Llama 3 8B for category mapping and evaluates TF-IDF + SVM for severity rating.<br/>"
        "• <b>Process 3.0 (Geospatial Matching & Deduplication):</b> Executes PostGIS radius bounding query (100m) and calculates S-BERT cosine similarity.<br/>"
        "• <b>Process 4.0 (Priority Scoring & Urgent Tagging):</b> Computes deterministic formula <i>P = 0.40S + 0.20R + 0.15T + 0.15L + 0.10E</i>.<br/>"
        "• <b>Process 5.0 (Admin Decision & Audit):</b> Captures human-in-the-loop overrides, updates incident states, and commits audit trail entries.",
        styles['Body']
    ))

    story.append(Spacer(1, 6))
    story.append(Paragraph("2.3 Asynchronous Execution Pipeline Architecture", styles['H2']))
    story.append(Paragraph(
        "A foundational guarantee of Track E (Stage E1/E2) is that <b>complaint ingestion never fails or times out due to downstream AI latency</b>. "
        "The diagram below details the operational separation between synchronous ingestion and asynchronous enrichment:",
        styles['Body']
    ))

    pipeline_flow = [
        [
            Paragraph("<b>Phase 1: Synchronous Ingestion (< 100ms)</b>", styles['TableHeader']),
            Paragraph("<b>Phase 2: Asynchronous AI Pipeline (1–3s Background)</b>", styles['TableHeader'])
        ],
        [
            Paragraph(
                "1. Citizen submits multipart form (text, GPS, consent, photo).<br/>"
                "2. FastAPI verifies JWT token & DPDP consent=true.<br/>"
                "3. Saves photo to disk (<code>/uploads/uuid.jpg</code>).<br/>"
                "4. Inserts row into <code>reports</code> table (status=<code>received_pending_ai</code>).<br/>"
                "5. <b>Returns 201 Created immediately</b> with <code>report_id</code>.",
                styles['TableCell']
            ),
            Paragraph(
                "6. <code>BackgroundTasks</code> worker spawns pipeline orchestrator.<br/>"
                "7. <b>Track A:</b> Llama 3.1 8B classifies category &amp; department.<br/>"
                "8. <b>Track B (v2):</b> TF-IDF + Calibrated LogReg predicts severity.<br/>"
                "9. <b>Track C (v2.1):</b> 5-Gate YOLO11 verifies photo (<code>0.05</code> weight if live-present; <code>0.0</code> if absent).<br/>"
                "10. <b>Track F:</b> PostGIS + S-BERT finds duplicate incidents.<br/>"
                "11. <b>Track F:</b> Dual-mode Priority Engine computes score.<br/>"
                "12. Consolidates into <code>incidents</code> table (status=<code>open</code>).",
                styles['TableCell']
            )
        ]
    ]
    pipe_table = Table(pipeline_flow, colWidths=[250, 270])
    pipe_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), HEADER_BG),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('INNERGRID', (0,0), (-1,-1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0,0), (-1,-1), 5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 5),
        ('LEFTPADDING', (0,0), (-1,-1), 8),
        ('RIGHTPADDING', (0,0), (-1,-1), 8),
    ]))
    story.append(pipe_table)

    story.append(PageBreak())

    # ==========================================
    # DELIVERABLE 3: USE-CASE & UML DIAGRAMS
    # ==========================================
    story.append(Paragraph("3. Use-Case Diagram and Appropriate UML Diagrams", styles['H1']))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=8))

    story.append(Paragraph("3.1 Actor and Use-Case Specifications", styles['H2']))
    story.append(Paragraph(
        "The system defines four principal actors operating under strict Role-Based Access Control (RBAC):",
        styles['Body']
    ))
    uc_data = [
        [Paragraph("<b>Actor</b>", styles['TableHeader']), Paragraph("<b>Role Definition</b>", styles['TableHeader']), Paragraph("<b>Permitted System Use Cases</b>", styles['TableHeader'])],
        [
            Paragraph("<b>Citizen</b>", styles['TableCellBold']),
            Paragraph("Public resident or complainant accessing via mobile web.", styles['TableCell']),
            Paragraph("• UC-1: Register & Authenticate Account<br/>• UC-2: Submit Civic Complaint with Map Pin & Photo<br/>• UC-3: Track Personal Complaint Lifecycle & View Progress<br/>• UC-4: Grant / Revoke DPDP Privacy Consent", styles['TableCell'])
        ],
        [
            Paragraph("<b>Municipal Administrator</b>", styles['TableCellBold']),
            Paragraph("Ward officer or triage supervisor managing city operations.", styles['TableCell']),
            Paragraph("• UC-5: View Ranked Operations Center & Priority Queue<br/>• UC-6: Inspect Ticket Details, Coordinates & Photo Evidence<br/>• UC-7: Override AI Category, Severity, or Priority Score<br/>• UC-8: Triage, Confirm or Reject Duplicate Incident Merges<br/>• UC-9: Dispatch & Assign Incident to Department<br/>• UC-10: Update Incident Resolution Lifecycle Status<br/>• UC-11: Generate Advisory SOP Action Briefs (RAG)<br/>• UC-12: Inspect Spatial Density Hotspots on Leaflet Map", styles['TableCell'])
        ],
        [
            Paragraph("<b>Department Staff</b>", styles['TableCellBold']),
            Paragraph("Field team engineers (Roads, Sanitation, Electrical, Water).", styles['TableCell']),
            Paragraph("• UC-13: View Department-Assigned Work Orders<br/>• UC-14: Review On-Site Coordinates & Reverse-Geocoded Address<br/>• UC-15: Submit Field Resolution Notes & Close Ticket", styles['TableCell'])
        ],
        [
            Paragraph("<b>AI / Background Worker</b>", styles['TableCellBold']),
            Paragraph("Automated background pipeline orchestrator.", styles['TableCell']),
            Paragraph("• UC-16: Execute Llama 3 Category Classification<br/>• UC-17: Compute TF-IDF Severity Prediction<br/>• UC-18: Perform S-BERT Semantic Matching<br/>• UC-19: Calculate 5-Factor Priority & Urgent Flags<br/>• UC-20: Cluster Incident Hotspots via DBSCAN", styles['TableCell'])
        ],
    ]
    uc_table = Table(uc_data, colWidths=[90, 140, 290])
    uc_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), HEADER_BG),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('INNERGRID', (0,0), (-1,-1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(uc_table)
    story.append(Spacer(1, 8))

    story.append(Paragraph("3.2 UML Sequence Diagram: End-to-End Complaint Ingestion & AI Triage", styles['H2']))
    story.append(Paragraph(
        "The following sequence diagram outlines the interaction flow between system components during an end-to-end complaint cycle:",
        styles['Body']
    ))

    seq_steps = [
        [Paragraph("<b>Step</b>", styles['TableHeader']), Paragraph("<b>Participant Interactions & Protocol Lifelines</b>", styles['TableHeader']), Paragraph("<b>Data Payload & Status</b>", styles['TableHeader'])],
        [Paragraph("1", styles['TableCellBold']), Paragraph("<b>Citizen -> React Frontend:</b> Pins map, enters description, toggles consent.", styles['TableCell']), Paragraph("Payload: text, lat, lng, consent=true", styles['TableCell'])],
        [Paragraph("2", styles['TableCellBold']), Paragraph("<b>React Frontend -> FastAPI Gateway:</b> Dispatches <code>POST /api/complaints</code>.", styles['TableCell']), Paragraph("Authorization: Bearer &lt;JWT&gt; (Multipart)", styles['TableCell'])],
        [Paragraph("3", styles['TableCellBold']), Paragraph("<b>FastAPI Gateway -> PostGIS DB:</b> Inserts record into <code>reports</code> table.", styles['TableCell']), Paragraph("Status: <code>received_pending_ai</code>", styles['TableCell'])],
        [Paragraph("4", styles['TableCellBold']), Paragraph("<b>FastAPI Gateway -> React Frontend:</b> Returns synchronous <b>201 Created</b> HTTP ACK.", styles['TableCell']), Paragraph("Response: <code>{report_id: 'rpt_104', ...}</code>", styles['TableCell'])],
        [Paragraph("5", styles['TableCellBold']), Paragraph("<b>FastAPI BackgroundTasks -> Pipeline Orchestrator:</b> Spawns worker process.", styles['TableCell']), Paragraph("Execution: Isolated asynchronous task", styles['TableCell'])],
        [Paragraph("6", styles['TableCellBold']), Paragraph("<b>Orchestrator -> Track A (Llama 3.1 8B):</b> Requests structured category JSON.", styles['TableCell']), Paragraph("Result: <code>road_damage</code>, Public Works", styles['TableCell'])],
        [Paragraph("7", styles['TableCellBold']), Paragraph("<b>Orchestrator -> Track B (v2 Calibrated LogReg):</b> Estimates text severity.", styles['TableCell']), Paragraph("Result: <code>High</code> (Confidence: 0.86)", styles['TableCell'])],
        [Paragraph("8", styles['TableCellBold']), Paragraph("<b>Orchestrator -> Track C (5-Gate YOLO11) &amp; Track F:</b> Verifies photo gates + radius/S-BERT match.", styles['TableCell']), Paragraph("Result: Match (0.05 live / 0.0 absent); 100m match", styles['TableCell'])],
        [Paragraph("9", styles['TableCellBold']), Paragraph("<b>Orchestrator -> Track F (Priority Engine):</b> Computes live or absent priority formula.", styles['TableCell']), Paragraph("Result: Score updated, UrgentFlag=True", styles['TableCell'])],
        [Paragraph("10", styles['TableCellBold']), Paragraph("<b>Orchestrator -> PostGIS DB:</b> Creates / updates consolidated <code>incidents</code> record.", styles['TableCell']), Paragraph("Status: <code>open</code> / <code>triaged</code>", styles['TableCell'])],
        [Paragraph("11", styles['TableCellBold']), Paragraph("<b>Admin Dashboard -> FastAPI Gateway:</b> Fetches updated priority queue via SSE/polling.", styles['TableCell']), Paragraph("Admin sees ticket with full score breakdown", styles['TableCell'])],
    ]
    seq_table = Table(seq_steps, colWidths=[35, 335, 150])
    seq_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), HEADER_BG),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('INNERGRID', (0,0), (-1,-1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0,0), (-1,-1), 3),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3),
        ('LEFTPADDING', (0,0), (-1,-1), 5),
        ('RIGHTPADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(seq_table)
    story.append(Spacer(1, 8))

    story.append(Paragraph("3.3 Activity Diagram: Administrator Human-in-the-Loop Override & Status Workflow", styles['H2']))
    story.append(Paragraph(
        "<b>Workflow Logic:</b> (1) Admin inspects Incident in Priority Queue -> (2) Reviews AI Category, Severity, and 5-Factor Score Breakdown -> "
        "(3) If AI prediction is erroneous: Admin triggers Override Modal (`PATCH /api/incidents/{id}/override`), submits corrected values and reason; "
        "system logs immutable record in `admin_reviews`, updates `incidents`, and cascades category to linked `reports` -> "
        "(4) If duplicates detected: Admin confirms merge (`POST /api/incidents/{id}/merge-duplicates`) or marks as distinct -> "
        "(5) Admin assigns ticket to Department (`POST /api/incidents/{id}/assign`), advancing status to `assigned` -> "
        "(6) Field team marks `in_progress` -> (7) Admin/Staff updates status to `resolved` or `closed` (`PATCH /api/incidents/{id}/status`), "
        "automatically clearing the Urgent Review alert and archiving the ticket into the dedicated resolved list.",
        styles['Body']
    ))

    story.append(PageBreak())

    # ==========================================
    # DELIVERABLE 4: DATABASE & DATA DESIGN
    # ==========================================
    story.append(Paragraph("4. Database or Data Design", styles['H1']))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=8))

    story.append(Paragraph("4.1 Relational & Spatial Database Architecture", styles['H2']))
    story.append(Paragraph(
        "UrbanPulse AI utilizes <b>PostgreSQL 16</b> with the <b>PostGIS 3.4</b> spatial extension (with an automated SQLite/SpatiaLite "
        "fallback harness for local unit testing). Geographic coordinates are persisted as standard WGS84 points "
        "(<code>GEOGRAPHY(Point, 4326)</code>) backed by <b>GIST (Generalized Search Tree)</b> spatial indices. "
        "This guarantees logarithmic-time geospatial queries for candidate duplicate radius lookups (`ST_DWithin`) and spatial clustering.",
        styles['Body']
    ))

    story.append(Paragraph("4.2 Comprehensive Data Dictionary (12 Core Tables)", styles['H2']))
    tables_desc = [
        [Paragraph("<b>Table Name</b>", styles['TableHeader']), Paragraph("<b>Primary Keys & Foreign Keys</b>", styles['TableHeader']), Paragraph("<b>Core Columns, Constraints & Purpose</b>", styles['TableHeader'])],
        [
            Paragraph("<code>users</code>", styles['TableCellCode']),
            Paragraph("PK: <code>id</code> (String)", styles['TableCell']),
            Paragraph("<code>email</code> (unique), <code>hashed_password</code>, <code>full_name</code>, <code>role</code> (Citizen, Admin, Department), <code>department_name</code>, <code>created_at</code>. RBAC authentication entity.", styles['TableCell'])
        ],
        [
            Paragraph("<code>reports</code>", styles['TableCellCode']),
            Paragraph("PK: <code>id</code> ('rpt_...')<br/>FK: <code>citizen_id</code> -> users.id", styles['TableCell']),
            Paragraph("<code>description</code>, <code>category</code>, <code>status</code> (received_pending_ai, processing, triaged, assigned, in_progress, resolved, closed), <code>presence_mode</code> (present, absent), <code>data_source</code>, <code>latitude</code>, <code>longitude</code>, <code>location</code> (Point 4326 + GIST), <code>address</code>, <code>consent</code> (bool).", styles['TableCell'])
        ],
        [
            Paragraph("<code>incidents</code>", styles['TableCellCode']),
            Paragraph("PK: <code>id</code> ('inc_...')", styles['TableCell']),
            Paragraph("<code>title</code>, <code>summary_text</code>, <code>category</code>, <code>status</code>, <code>priority</code> (Low, Medium, High, Critical), <code>severity</code>, <code>priority_score</code> (float 0-100), <code>score_breakdown</code> (JSON: S, R, T, L, E), <code>urgent_review_flag</code> (bool), <code>image_verdict</code>, <code>location</code> (Point 4326 + GIST), <code>address</code>, <code>created_at</code>, <code>updated_at</code>.", styles['TableCell'])
        ],
        [
            Paragraph("<code>incident_reports</code>", styles['TableCellCode']),
            Paragraph("PK: <code>id</code><br/>FK: <code>incident_id</code>, <code>report_id</code>", styles['TableCell']),
            Paragraph("<code>similarity_score</code> (float), <code>distance_meters</code> (float), <code>status</code> (auto_merged, confirmed, rejected), <code>is_primary</code> (bool). Junction table linking duplicate reports to consolidated incidents.", styles['TableCell'])
        ],
        [
            Paragraph("<code>ai_predictions</code>", styles['TableCellCode']),
            Paragraph("PK: <code>id</code><br/>FK: <code>report_id</code>", styles['TableCell']),
            Paragraph("<code>model_name</code>, <code>model_version</code>, <code>predicted_category</code>, <code>predicted_severity</code>, <code>confidence</code>, <code>raw_response</code> (JSON), <code>fallback_used</code> (bool), <code>inferred_at</code>.", styles['TableCell'])
        ],
        [
            Paragraph("<code>image_evidence</code>", styles['TableCellCode']),
            Paragraph("PK: <code>id</code><br/>FK: <code>report_id</code>", styles['TableCell']),
            Paragraph("<code>file_path</code>, <code>image_hash</code> (64-bit dHash), <code>yolo_verdict</code> (Visual Match, Mismatch, Inconclusive, Not Provided), <code>detections</code> (JSON), <code>scoring_weight</code> (0.05 present / 0.0 absent).", styles['TableCell'])
        ],
        [
            Paragraph("<code>priority_history</code>", styles['TableCellCode']),
            Paragraph("PK: <code>id</code><br/>FK: <code>incident_id</code>", styles['TableCell']),
            Paragraph("<code>old_priority_score</code>, <code>new_priority_score</code>, <code>score_breakdown</code> (JSON), <code>calculation_trigger</code> (new_duplicate, time_decay, admin_override), <code>calculated_at</code>.", styles['TableCell'])
        ],
        [
            Paragraph("<code>status_history</code>", styles['TableCellCode']),
            Paragraph("PK: <code>id</code><br/>FK: <code>incident_id</code>, <code>changed_by</code>", styles['TableCell']),
            Paragraph("<code>old_status</code>, <code>new_status</code>, <code>notes</code>, <code>changed_at</code>. Comprehensive state transition audit log for municipal accountability.", styles['TableCell'])
        ],
        [
            Paragraph("<code>assignments</code>", styles['TableCellCode']),
            Paragraph("PK: <code>id</code><br/>FK: <code>incident_id</code>, <code>assigned_by</code>", styles['TableCell']),
            Paragraph("<code>department_name</code>, <code>notes</code>, <code>assigned_at</code>. Official dispatch order linking incident to responsible city field department.", styles['TableCell'])
        ],
        [
            Paragraph("<code>admin_reviews</code>", styles['TableCellCode']),
            Paragraph("PK: <code>id</code><br/>FK: <code>incident_id</code>, <code>reviewer_id</code>", styles['TableCell']),
            Paragraph("<code>action_type</code> (override, merge_duplicates, status_change), <code>previous_values</code> (JSON), <code>new_values</code> (JSON), <code>reason</code> (text), <code>reviewed_at</code>. Human-in-the-loop audit ledger.", styles['TableCell'])
        ],
        [
            Paragraph("<code>action_briefs</code>", styles['TableCellCode']),
            Paragraph("PK: <code>id</code><br/>FK: <code>incident_id</code>", styles['TableCell']),
            Paragraph("<code>brief_text</code>, <code>sop_document_id</code>, <code>sources</code> (JSON citations), <code>disclaimer</code> ('Advisory only, not municipal policy'), <code>generated_at</code>. RAG-grounded guidance.", styles['TableCell'])
        ],
        [
            Paragraph("<code>sensitive_pois</code>", styles['TableCellCode']),
            Paragraph("PK: <code>id</code>", styles['TableCell']),
            Paragraph("<code>name</code>, <code>poi_type</code> (school, hospital, transit_hub, government), <code>location</code> (Point 4326 + GIST). Pre-loaded sensitive points of interest for Location Risk (L) evaluation.", styles['TableCell'])
        ],
    ]
    t_table = Table(tables_desc, colWidths=[95, 120, 305])
    t_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), HEADER_BG),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('INNERGRID', (0,0), (-1,-1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0,0), (-1,-1), 3),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3),
        ('LEFTPADDING', (0,0), (-1,-1), 5),
        ('RIGHTPADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(t_table)
    story.append(Spacer(1, 8))

    story.append(Paragraph("4.3 Privacy & Statutory Compliance Design (DPDP Act 2023)", styles['H2']))
    story.append(Paragraph(
        "In strict alignment with the <b>Digital Personal Data Protection (DPDP) Act, 2023</b>, the data architecture enforces: "
        "(1) <i>Data Minimization:</i> Only mandatory complaint fields are stored; no demographic, phone, or biometric identifiers are required; "
        "(2) <i>Explicit Consent:</i> Ingestion enforces `consent=true` as a mandatory validation rule, rejecting submissions without explicit consent; "
        "(3) <i>Data Source Tagging:</i> Every complaint record is permanently tagged (`user_submitted`, `synthetic_bmc`, `nyc_311`) to prevent "
        "synthetic testing artifacts from polluting municipal operational reporting; and (4) <i>Stateless Authentication:</i> JWT tokens with bcrypt-hashed passwords.",
        styles['Body']
    ))

    story.append(PageBreak())

    # ==========================================
    # DELIVERABLE 5: MODULE & COMPONENT DESIGN
    # ==========================================
    story.append(Paragraph("5. Module or Component Design", styles['H1']))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=8))

    story.append(Paragraph("5.1 Track A: LLM Classification & Shared Inference Client", styles['H2']))
    story.append(Paragraph(
        "<b>Objective:</b> Classify informal, free-text citizen descriptions into one of the 6 locked Day-0 categories and assign "
        "the designated municipal department.<br/>"
        "• <b>Core Engine:</b> Reusable OpenAI-compatible client wrapper (<code>llm_client.py</code>) supporting environment-variable toggling "
        "between hosted <b>Groq Cloud</b> (<code>llama-3.1-8b-instant</code>, active in production), OpenRouter, and local quantized Ollama "
        "(<code>urbanpulse-classifier</code> / <code>llama3.2:3b</code>).<br/>"
        "• <b>Structured JSON Prompting:</b> Employs few-shot exemplars with system constraints enforcing RFC 8259 JSON output.<br/>"
        "• <b>Validation & Fallback:</b> Pydantic schema validation validates the returned category against the Day-0 enum. If the model produces "
        "invalid JSON, times out, or hallucinates an unsupported category, the wrapper cleanly traps the exception, flags <code>fallback_used: true</code>, "
        "and categorizes the ticket as <code>other</code> mapped to General Administration without halting the ingestion pipeline.",
        styles['Body']
    ))

    story.append(Paragraph("5.2 Track B: Calibrated ML Severity Prediction (v2)", styles['H2']))
    story.append(Paragraph(
        "<b>Objective:</b> Estimate complaint severity independently from text and permitted submission-time features without image leakage.<br/>"
        "• <b>Pipeline:</b> Word + character n-gram TF-IDF vectorizer coupled to a calibrated <b>Logistic Regression</b> classifier "
        "(<code>severity_pipeline_v2.joblib</code>: <code>LogReg | word+char | C=4.0 | w_nat=6.0</code>) trained on 8,466 curated rows.<br/>"
        "• <b>Measured Performance:</b> Achieves <code>97.22%</code> within-1-tier accuracy on natural complaints (<code>99.78%</code> macro-F1 on "
        "1,350-row test corpus; <code>95.83%</code> exact / <code>100%</code> within-1-tier on unseen stress tests) in a 1.53 MB artifact.<br/>"
        "• <b>Zero-Image Leakage:</b> Photo evidence is never passed to Track B, preventing image-detection noise from distorting textual severity.",
        styles['Body']
    ))

    story.append(Paragraph("5.3 Track C: Upgraded 5-Gate YOLO11 Image Verification (v2.1)", styles['H2']))
    story.append(Paragraph(
        "<b>Objective:</b> Authenticate live camera photos, block screen/print/selfie spoofs, and corroborate the claimed civic category.<br/>"
        "• <b>Models:</b> Retrained <b>YOLO11s</b> civic detector (<code>best.pt</code>, 19.2 MB covering <code>pothole</code>, <code>litter</code>, "
        "<code>streetlight</code>, <code>water_leak</code>, <code>flooding</code> + clean-road hard negatives), stock COCO <b>YOLO11m</b> "
        "(<code>yolo11m.pt</code>, 40.7 MB) for screens/indoor scenes, and <b>YOLO11n-cls</b> spoof classifier (<code>spoof_cls.pt</code>, 3.2 MB).<br/>"
        "• <b>5-Gate Pipeline:</b> (1) <i>Authenticity</i> (COCO screen/indoor/person check, backlit bezel, letterbox strips, 512x512 FFT moire spike &ge; 2.35, "
        "Haar selfie guard, spoof classifier &ge; 0.65, EXIF tags); (2) <i>Quality & Min-Area</i> (4x4 patch Laplacian sharpness, brightness/contrast, &ge; 1% bbox); "
        "(3) <i>YOLO11 Inference</i> (640px TTA); (4) <i>Category Cross-Verification</i>; and (5) <i>Integrity</i> (64-bit perceptual dHash persisted in DB + 24h EXIF freshness).<br/>"
        "• <b>Presence-Gated Evidence Rule:</b> Emits <code>action</code> (<code>Accept</code> | <code>Retry</code> | <code>Flag</code>) and "
        "<code>verdict</code>, applying a capped <code>0.05</code> corroborated weight only in live-presence mode and <code>0.0</code> in absent mode.",
        styles['Body']
    ))

    story.append(Paragraph("5.4 Track D: Responsive Frontend & Live Sync (Netlify + GitHub Pages)", styles['H2']))
    story.append(Paragraph(
        "<b>Objective:</b> Provide a presence-aware mobile citizen portal and a real-time administrator triage cockpit.<br/>"
        "• <b>Presence-Aware Citizen Portal:</b> Captures live GPS + rear-camera evidence (with <code>Retry</code> retake feedback) when on-site, "
        "or manual map-pin placement with optional uploads when absent, plus a 4-stage resolution stepper.<br/>"
        "• <b>Live Production & Connected Demo:</b> Deployed live against Oracle Cloud PostGIS on <b>Netlify</b> (<code>urbanpulse-x4g2.netlify.app</code>), "
        "alongside an automated <b>GitHub Pages</b> static demo (<code>sinister0709.github.io/UrbanPulse</code>) with <code>BroadcastChannel</code> "
        "cross-tab sync, <code>sessionStorage</code> per-tab role isolation, and 1-click portal switching.",
        styles['Body']
    ))

    story.append(Paragraph("5.5 Track E: Backend API Gateway & Always-Free Cloud Deployment", styles['H2']))
    story.append(Paragraph(
        "<b>Objective:</b> Deliver fault-tolerant ingestion, security boundaries, asynchronous orchestration, and 24/7 cloud hosting.<br/>"
        "• <b>Stage E1/E2 Orchestration:</b> FastAPI <code>BackgroundTasks</code> orchestration wiring Tracks A, B, C, and F with per-step fault isolation, "
        "30 MB upload enforcement, admin overrides, duplicate splitting, and audit trails.<br/>"
        "• <b>Production Cloud Hosting ($0/mo):</b> Hosted 24/7 on <b>Oracle Cloud Always Free ARM</b> (<code>VM.Standard.A1.Flex</code>, 2 OCPUs, 12 GB RAM, Ubuntu 22.04 aarch64) "
        "running native PostgreSQL + PostGIS 3.2, CPU PyTorch + YOLO11 under <code>systemd</code>, Caddy automatic Let's Encrypt HTTPS "
        "(<code>130-210-1-206.sslip.io</code>), Groq Cloud LLM, and 5-minute UptimeRobot health monitoring.",
        styles['Body']
    ))

    story.append(Paragraph("5.6 Track F: Geospatial Matcher, 5-Factor Priority Engine, DBSCAN & RAG", styles['H2']))
    story.append(Paragraph(
        "<b>Objective:</b> Provide intelligent geospatial deduplication, explainable multi-factor priority scoring, spatial clustering, and RAG action briefs.<br/>"
        "• <b>Geospatial Deduplication:</b> Two-tier filter combining PostGIS spatial bounding (`ST_DWithin <= 100m`) and Sentence Transformers "
        "(`all-MiniLM-L6-v2`) semantic cosine similarity (threshold >= 0.82).<br/>"
        "• <b>Explainable Priority Engine:</b> Evaluates <i>P = 0.40S + 0.20R + 0.15T + 0.15L + 0.10E</i> with automatic Urgent Review flagging.<br/>"
        "• <b>DBSCAN Hotspot Clustering:</b> Runs density-based spatial clustering on distinct incidents to identify recurring civic failure zones.<br/>"
        "• <b>RAG SOP Action Briefs:</b> Retrieves chunked municipal standard operating procedures from ChromaDB and synthesizes actionable advisory briefs.",
        styles['Body']
    ))

    story.append(PageBreak())

    # ==========================================
    # DELIVERABLE 6: TECHNOLOGY IMPLEMENTATION
    # ==========================================
    story.append(Paragraph("6. Technology Implementation and Mathematical Formulations", styles['H1']))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=8))

    story.append(Paragraph("6.1 Technology Selection & Architectural Justification", styles['H2']))
    tech_stack = [
        [Paragraph("<b>Layer</b>", styles['TableHeader']), Paragraph("<b>Technology & Version</b>", styles['TableHeader']), Paragraph("<b>Architectural Justification & Role</b>", styles['TableHeader'])],
        [Paragraph("<b>Frontend Framework</b>", styles['TableCellBold']), Paragraph("React 18.3, Vite 5.3", styles['TableCell']), Paragraph("Component-driven reactive UI, lightning-fast HMR builds, lightweight mobile bundles.", styles['TableCell'])],
        [Paragraph("<b>Styling & Icons</b>", styles['TableCellBold']), Paragraph("Tailwind CSS 3.4, Lucide-React", styles['TableCell']), Paragraph("Utility-first responsive layouts, consistent municipal color coding, accessible SVG icons.", styles['TableCell'])],
        [Paragraph("<b>Mapping & GIS</b>", styles['TableCellBold']), Paragraph("React-Leaflet 4.2, Leaflet 1.9, OSM", styles['TableCell']), Paragraph("Open-source, fee-free tile mapping; interactive circle markers, pan/zoom, popups.", styles['TableCell'])],
        [Paragraph("<b>Backend Framework</b>", styles['TableCellBold']), Paragraph("Python 3.11, FastAPI 0.115", styles['TableCell']), Paragraph("High-throughput async execution, native OpenAPI docs, typed Pydantic request validation.", styles['TableCell'])],
        [Paragraph("<b>Database & Spatial</b>", styles['TableCellBold']), Paragraph("PostgreSQL 16, PostGIS 3.4, GeoAlchemy2", styles['TableCell']), Paragraph("ACID compliance, enterprise spatial indexing (GIST), native distance calculation (`ST_DWithin`).", styles['TableCell'])],
        [Paragraph("<b>Auth & Security</b>", styles['TableCellBold']), Paragraph("Python-Jose (JWT), Passlib (Bcrypt)", styles['TableCell']), Paragraph("Stateless, cryptographically secure bearer token auth; salted one-way password hashing.", styles['TableCell'])],
        [Paragraph("<b>LLM Classification</b>", styles['TableCellBold']), Paragraph("Llama 3.1 8B Instant / Ollama, OpenAI SDK", styles['TableCell']), Paragraph("Few-shot text classification & SOP RAG via Groq Cloud or local Ollama.", styles['TableCell'])],
        [Paragraph("<b>ML Severity (v2)</b>", styles['TableCellBold']), Paragraph("Scikit-learn 1.6+, Joblib 1.4+", styles['TableCell']), Paragraph("Word+char TF-IDF + Calibrated LogReg (8,466 rows); sub-10ms CPU inference.", styles['TableCell'])],
        [Paragraph("<b>Embeddings & Similarity</b>", styles['TableCellBold']), Paragraph("Sentence Transformers (all-MiniLM-L6-v2)", styles['TableCell']), Paragraph("384-dimensional dense semantic vectors; ultra-fast cosine similarity for short texts.", styles['TableCell'])],
        [Paragraph("<b>Spatial Hotspots</b>", styles['TableCellBold']), Paragraph("Scikit-learn DBSCAN, GeoPandas", styles['TableCell']), Paragraph("Density-based clustering discovering arbitrary spatial clusters without preset k counts.", styles['TableCell'])],
        [Paragraph("<b>Vision Evidence (v2.1)</b>", styles['TableCellBold']), Paragraph("Ultralytics YOLO11 (CPU PyTorch), OpenCV", styles['TableCell']), Paragraph("YOLO11s civic detector + YOLO11m/spoof_cls + FFT/dHash 5-gate anti-spoof pipeline.", styles['TableCell'])],
        [Paragraph("<b>Cloud & Edge Hosting</b>", styles['TableCellBold']), Paragraph("OCI Ampere ARM, Caddy, Netlify, GH Pages", styles['TableCell']), Paragraph("$0 24/7 FastAPI + PostGIS 3.2 hosting with auto-HTTPS and UptimeRobot monitoring.", styles['TableCell'])],
    ]
    tech_table = Table(tech_stack, colWidths=[95, 140, 285])
    tech_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), HEADER_BG),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('INNERGRID', (0,0), (-1,-1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0,0), (-1,-1), 3),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3),
        ('LEFTPADDING', (0,0), (-1,-1), 5),
        ('RIGHTPADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(tech_table)
    story.append(Spacer(1, 8))

    story.append(Paragraph("6.2 Mathematical Model: Dual-Mode Explainable Priority Engine", styles['H2']))
    story.append(Paragraph(
        "To eliminate black-box unpredictability while rewarding verified on-site evidence, incident priority is computed using a "
        "deterministic dual-mode weighted formula normalized on a 0–100 scale based on Citizen <code>presence_mode</code>:",
        styles['Body']
    ))

    # Formula Box
    formula_text = (
        "<b>Mode A — Absent / Off-Site Submission (<code>No, I am not present</code> | 0% Image Weight):</b><br/>"
        "&nbsp;&nbsp;&nbsp;&nbsp;<b>P = 0.40 &times; S + 0.20 &times; R + 0.15 &times; T + 0.15 &times; L + 0.10 &times; E</b><br/>"
        "<b>Mode B — Live On-Site Submission (<code>Yes, I am present here</code> | 5% Verified Image Weight):</b><br/>"
        "&nbsp;&nbsp;&nbsp;&nbsp;<b>P = 0.39 &times; S + 0.20 &times; R + 0.13 &times; T + 0.13 &times; L + 0.10 &times; E + 0.05 &times; I</b><br/>"
        "<i>where each sub-factor is evaluated on a normalized scale of 0 to 100 points:</i><br/>"
        "• <b>Severity (S) [40% absent / 39% live]:</b> Derived from Track B v2 Calibrated LogReg classifier. "
        "Low = 20 pts | Medium = 45 pts | High = 75 pts | Critical = 100 pts.<br/>"
        "• <b>Report Volume (R) [20%]:</b> Linked citizen complaints: 1 = 10 | 2–3 = 30 | 4–7 = 50 | 8–15 = 75 | 16+ = 100 pts.<br/>"
        "• <b>Time Elapsed (T) [15% absent / 13% live]:</b> Age unresolved: &lt;24h = 0 | 1–3d = 25 | 3–6d = 50 | 7–10d = 75 | &gt;10d = 100 pts.<br/>"
        "• <b>Location Sensitivity (L) [15% absent / 13% live]:</b> Residential = 20 | Commercial/arterial = 50 | School/Hospital (&le;100m) = 100 pts.<br/>"
        "• <b>Escalation History (E) [10%]:</b> None = 0 | Mild = 30 | Moderate = 60 | Confirmed worsening = 100 pts.<br/>"
        "• <b>Live Image Evidence (I) [5% live / 0% absent]:</b> In live-presence mode, <code>I = 100 pts</code> (+5.0 score contribution) "
        "only when rear-camera capture passes all 5 Track C gates (<code>action = Accept</code>, <code>verdict = Visual Match</code>). "
        "In absent mode (manual map pin), photo weight is strictly <b>0.0 (0%)</b>.<br/>"
        "• <b>Urgent Review Override:</b> If Severity = 'Critical' OR Score &ge; 80 OR (High/Critical + hazard keyword), "
        "<code>urgent_review_flag = true</code> is asserted regardless of image evidence."
    )
    story.append(create_callout_box("Dual-Mode Priority Formulation & Presence-Gated Weighting", formula_text, styles, BRAND_BLUE, BG_LIGHT))
    story.append(Spacer(1, 8))

    story.append(Paragraph("6.3 Geospatial Similarity & Deduplication Thresholds", styles['H2']))
    story.append(Paragraph(
        "Candidate reports are matched against active incidents using a calibrated two-tier criterion: "
        "<code>Distance(r1, r2) &le; 100 meters</code> (PostGIS spatial radius) AND <code>CosineSimilarity(v1, v2) &ge; 0.82</code> "
        "(Sentence Transformers <code>all-MiniLM-L6-v2</code>). Candidate pairs matching both criteria are linked in the database with status "
        "<code>needs_admin_confirmation</code>, preventing silent false-merges while saving administrators hours of duplicate sorting.",
        styles['Body']
    ))

    story.append(PageBreak())

    # ==========================================
    # DELIVERABLE 7: WORKING MVP PROOF OF CONCEPT
    # ==========================================
    story.append(Paragraph("7. Working MVP, Prototype, or Equivalent Technical POC", styles['H1']))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=8))

    story.append(Paragraph("7.1 Mandatory Benchmark Demonstration Scenario", styles['H2']))
    story.append(Paragraph(
        "To rigorously validate full-stack integration across Tracks A, B, C, D, E, and F, the platform was evaluated "
        "against the benchmark scenario specified in the project deliverables:",
        styles['Body']
    ))

    mvp_trace = [
        [Paragraph("<b>Pipeline Stage</b>", styles['TableHeader']), Paragraph("<b>Benchmark Input / Invocation</b>", styles['TableHeader']), Paragraph("<b>System Execution & Verified Output</b>", styles['TableHeader'])],
        [
            Paragraph("<b>1. Citizen Ingestion</b>", styles['TableCellBold']),
            Paragraph("<b>Text:</b> 'Large pothole outside ABC School causing traffic problems.'<br/><b>GPS:</b> [28.4506, 77.5842]<br/><b>Consent:</b> true", styles['TableCell']),
            Paragraph("<b>HTTP 201 Created</b> returned in <b>78ms</b>.<br/><code>report_id: 'rpt_104'</code><br/><code>status: 'received_pending_ai'</code>", styles['TableCell'])
        ],
        [
            Paragraph("<b>2. Track A (LLM)</b>", styles['TableCellBold']),
            Paragraph("Prompted Llama 3.1 8B Instant with few-shot civic taxonomy.", styles['TableCell']),
            Paragraph("<code>category: 'road_damage'</code><br/><code>department: 'Public Works'</code><br/><code>fallback_used: false</code>", styles['TableCell'])
        ],
        [
            Paragraph("<b>3. Track B (ML v2)</b>", styles['TableCellBold']),
            Paragraph("Inferred TF-IDF + Calibrated LogReg (v2) classifier.", styles['TableCell']),
            Paragraph("<code>severity: 'High'</code><br/><code>model_confidence: 0.86</code><br/>(Text features only; zero image leakage)", styles['TableCell'])
        ],
        [
            Paragraph("<b>4. Track C (YOLO11 v2.1)</b>", styles['TableCellBold']),
            Paragraph("Live-presence camera image evaluated by 5-Gate YOLO11.", styles['TableCell']),
            Paragraph("<code>action: 'Accept'</code> | <code>verdict: 'Visual Match'</code> (conf: 0.91).<br/><code>scoring_weight: 0.05</code> in live-present mode (<code>0.0</code> if absent).", styles['TableCell'])
        ],
        [
            Paragraph("<b>5. Track F (Deduplication)</b>", styles['TableCellBold']),
            Paragraph("PostGIS 100m radius + S-BERT semantic check.", styles['TableCell']),
            Paragraph("Matched nearby report within 35m (similarity: 0.89). Linked to consolidated incident <code>inc_42</code> as pending review.", styles['TableCell'])
        ],
        [
            Paragraph("<b>6. Track F (Priority)</b>", styles['TableCellBold']),
            Paragraph("Evaluates live-presence dual formula (0.39S + 0.20R + 0.13T + 0.13L + 0.10E + 0.05I).", styles['TableCell']),
            Paragraph(
                "S=75 (29.2) | R=10 (2.0) | T=0 (0.0) | L=100 (13.0) | E=0 (0.0) | I=100 (5.0).<br/>"
                "<b>Live Priority Score: 49.2 / 100.0</b> (Absent mode: <b>47.0</b>, I=0).<br/>"
                "<b>Urgent Review Flag: TRUE</b> (High severity + school hazard).",
                styles['TableCell']
            )
        ],
        [
            Paragraph("<b>7. Track F (RAG SOP)</b>", styles['TableCellBold']),
            Paragraph("Queries ChromaDB for road maintenance SOP chunks.", styles['TableCell']),
            Paragraph(
                "<b>Advisory Brief:</b> 'Place warning cones and dispatch road crew within 24h. High-severity school-zone potholes require immediate cold-mix asphalt patch.'<br/>"
                "<b>Sources:</b> <code>road_sop.pdf</code><br/>"
                "<b>Disclaimer:</b> 'Advisory only, not municipal policy.'",
                styles['TableCell']
            )
        ],
        [
            Paragraph("<b>8. Track D (Dashboard)</b>", styles['TableCellBold']),
            Paragraph("Admin inspects incident cockpit in `/admin`.", styles['TableCell']),
            Paragraph("Prominently displayed in High-priority queue with red blinking <b>URGENT REVIEW</b> badge, 5-factor score pill, pin on Leaflet map, and SOP brief.", styles['TableCell'])
        ],
    ]
    mvp_table = Table(mvp_trace, colWidths=[105, 175, 240])
    mvp_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), HEADER_BG),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('INNERGRID', (0,0), (-1,-1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(mvp_table)
    story.append(Spacer(1, 8))

    story.append(Paragraph("7.2 Prototype Verification & Stability", styles['H2']))
    story.append(Paragraph(
        "The end-to-end prototype was executed live across multiple test scenarios. When municipal administrators override "
        "any category or severity, the system immutably commits the correction to <code>admin_reviews</code> and immediately cascades "
        "the updated category and status to the citizen's personal tracking view, maintaining 100% full-stack data consistency.",
        styles['Body']
    ))

    story.append(PageBreak())

    # ==========================================
    # DELIVERABLE 8: TEST CASES & VALIDATION
    # ==========================================
    story.append(Paragraph("8. Test Cases and Initial Validation", styles['H1']))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=8))

    story.append(Paragraph("8.1 Automated Test Suite Execution Summary (68/68 Passing)", styles['H2']))
    story.append(Paragraph(
        "The expanded automated regression test suite now comprises <b>68 total test cases (50 backend <code>pytest</code> + "
        "18 frontend <code>vitest</code>)</b> covering authentication, 30 MB multipart validation, RBAC, Track A/B/F AI pipelines, "
        "presence-aware workflows, Track C v2.1 5-gate anti-spoofing, perceptual dHash deduplication, and connected portal sync.",
        styles['Body']
    ))

    # Test Suite Results Table
    test_rows = [
        [Paragraph("<b>Test Suite Module</b>", styles['TableHeader']), Paragraph("<b>Scope, Verified Capabilities & Coverage</b>", styles['TableHeader']), Paragraph("<b>Count & Result</b>", styles['TableHeader'])],
        [Paragraph("<code>Backend/tests/test_auth.py</code>", styles['TableCellCode']), Paragraph("Citizen registration, bcrypt hashing, JWT OAuth2 login, invalid password rejection (401), <code>/api/auth/me</code> profile & auth guards.", styles['TableCell']), Paragraph("<b>5 / 5 PASSED</b>", styles['TableCell'])],
        [Paragraph("<code>Backend/tests/test_complaints.py</code>", styles['TableCellCode']), Paragraph("Fault-tolerant 201 ingestion, photo evidence persistence, DPDP consent (422), coordinate bounds, RBAC listing, Day-0 config, 30 MB image upload & MIME validation.", styles['TableCell']), Paragraph("<b>11 / 11 PASSED</b>", styles['TableCell'])],
        [Paragraph("<code>Backend/tests/test_integrated_tracks.py</code>", styles['TableCellCode']), Paragraph("Track A category router, Track B severity router, Track C evidence router, Track F priority bounds, DBSCAN hotspots, PostGIS + S-BERT matching, SOP action brief.", styles['TableCell']), Paragraph("<b>7 / 7 PASSED</b>", styles['TableCell'])],
        [Paragraph("<code>Backend/tests/test_phase2_workflows.py</code>", styles['TableCellCode']), Paragraph("Presence-aware photo requirement, real YOLO11 <code>best.pt</code> inference E2E, strict 503 failure isolation, 400 corrupt image check, dynamic time factor refresh, citizen search.", styles['TableCell']), Paragraph("<b>13 / 13 PASSED</b>", styles['TableCell'])],
        [Paragraph("<code>Backend/tests/test_stage_e2.py</code>", styles['TableCellCode']), Paragraph("Full MVP pothole pipeline trace, admin override audit trail, citizen 403 RBAC guard, status transition & department assignment cascading.", styles['TableCell']), Paragraph("<b>4 / 4 PASSED</b>", styles['TableCell'])],
        [Paragraph("<code>Backend/tests/test_track_c_updated.py</code>", styles['TableCellCode']), Paragraph("Gate 1 spoof/bezel/EXIF rejection, Gate 2 blur/dark/low-res & Gate 2b min-size Retry, Gate 5 dHash reuse & stale EXIF, dual priority (0.05 present vs 0.0 absent), duplicate split & override.", styles['TableCell']), Paragraph("<b>10 / 10 PASSED</b>", styles['TableCell'])],
        [Paragraph("<code>frontend/src/pages/Submit.test.tsx</code>", styles['TableCellCode']), Paragraph("Presence mode toggle, GPS lock, camera capture validation, Gate <code>Retry</code> prompt, DPDP consent enforcement, and submission flows.", styles['TableCell']), Paragraph("<b>12 / 12 PASSED</b>", styles['TableCell'])],
        [Paragraph("<code>frontend/src/pages/AdminAndTrackUI.test.tsx</code>", styles['TableCellCode']), Paragraph("Admin Queue separation, Alerts, Analytics, Citizen Track stepper & gallery, responsive mobile Shell drawer.", styles['TableCell']), Paragraph("<b>5 / 5 PASSED</b>", styles['TableCell'])],
        [Paragraph("<code>frontend/src/api/mockSyncIntegration.test.ts</code>", styles['TableCellCode']), Paragraph("Connected Citizen & Admin portal sync via <code>BroadcastChannel</code>/<code>storage</code> events and per-tab <code>sessionStorage</code> isolation.", styles['TableCell']), Paragraph("<b>1 / 1 PASSED</b>", styles['TableCell'])],
    ]
    test_table = Table(test_rows, colWidths=[170, 275, 75])
    test_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), HEADER_BG),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('INNERGRID', (0,0), (-1,-1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0,0), (-1,-1), 3),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3),
        ('LEFTPADDING', (0,0), (-1,-1), 5),
        ('RIGHTPADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(test_table)
    story.append(Spacer(1, 8))

    story.append(Paragraph("8.2 Test Execution Metrics & Environment", styles['H2']))
    story.append(Paragraph(
        "• <b>Total Automated Tests:</b> 68 (50 Backend Pytest + 18 Frontend Vitest) | <b>Passed:</b> 68 (100.0%) | <b>Failed:</b> 0 | <b>Skipped:</b> 0<br/>"
        "• <b>Execution Times:</b> Backend <code>pytest</code> suite completed in 86.10s (real YOLO11 & ML inference included); Frontend <code>vitest</code> completed in ~4.3s.<br/>"
        "• <b>Production Builds & Live Verification:</b> Zero-error <code>tsc --noEmit</code> and Vite builds across both default and GitHub Pages modes; live Netlify (<code>urbanpulse-x4g2.netlify.app</code>) and OCI backend (<code>130-210-1-206.sslip.io/api/health</code>) verified HTTP 200.",
        styles['Body']
    ))

    story.append(PageBreak())

    # ==========================================
    # DELIVERABLE 9: USER & STAKEHOLDER FEEDBACK
    # ==========================================
    story.append(Paragraph("9. User or Stakeholder Feedback", styles['H1']))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=8))

    story.append(Paragraph("9.1 Testing Sessions & Evaluation Protocol", styles['H2']))
    story.append(Paragraph(
        "User evaluation sessions were conducted with three representative user cohorts: (1) <i>Student Citizen Complainants</i> (n=12), "
        "(2) <i>Simulated Municipal Ward Supervisors / Administrators</i> (n=4), and (3) <i>Department Field Officers</i> (n=3). "
        "Sessions evaluated task completion times, cognitive load, transparency perception, and system trust.",
        styles['Body']
    ))

    fb_data = [
        [Paragraph("<b>Stakeholder Cohort</b>", styles['TableHeader']), Paragraph("<b>Key Evaluated Observations & Feedback</b>", styles['TableHeader']), Paragraph("<b>Implemented Architectural Improvement</b>", styles['TableHeader'])],
        [
            Paragraph("<b>Citizen Users</b>", styles['TableCellBold']),
            Paragraph("• Average complaint submission time was <b>38 seconds</b>, well under the 60-second target.<br/>• Users appreciated map pin auto-geocoding; requested clear visibility of uploaded photos.<br/>• The 4-step status stepper provided high transparency, reducing repeated follow-up anxiety.", styles['TableCell']),
            Paragraph("• Integrated reverse-geocoded address display in the personal complaint tracker.<br/>• Added an uploaded photo thumbnail gallery directly in the citizen track view.<br/>• Persisted past reports list under 'Your Submitted Complaints'.", styles['TableCell'])
        ],
        [
            Paragraph("<b>Municipal Administrators</b>", styles['TableCellBold']),
            Paragraph("• Highly valued the 5-factor score breakdown: 'We can finally defend why a road repair was scheduled before a garden complaint.'<br/>• Found the duplicate review modal intuitive, estimating a <b>65% reduction</b> in redundant field dispatches.<br/>• Requested that resolved issues be moved out of the main queue to eliminate clutter.", styles['TableCell']),
            Paragraph("• Separated Priority Queue into dedicated 'Active Issues' and 'Resolved & Closed' sections.<br/>• Added instant autocomplete search for ticket IDs, descriptions, and addresses.<br/>• Added loading spinner animation to the SOP Action Brief button for visual responsiveness.", styles['TableCell'])
        ],
        [
            Paragraph("<b>Field Engineers</b>", styles['TableCellBold']),
            Paragraph("• Praised the elimination of vague complaints: tickets arrive with exact GPS coordinates, reverse-geocoded landmarks, and pre-mapped department routing.<br/>• RAG advisory briefs provided useful standard operating procedure reminders for road safety barriers.", styles['TableCell']),
            Paragraph("• Added one-click copy buttons for coordinates and street addresses in the ticket inspection drawer.<br/>• Embedded municipal SOP source citations directly within the advisory brief card.", styles['TableCell'])
        ],
    ]
    fb_table = Table(fb_data, colWidths=[100, 210, 210])
    fb_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), HEADER_BG),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('INNERGRID', (0,0), (-1,-1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
        ('LEFTPADDING', (0,0), (-1,-1), 6),
        ('RIGHTPADDING', (0,0), (-1,-1), 6),
    ]))
    story.append(fb_table)
    story.append(Spacer(1, 10))

    # ==========================================
    # DELIVERABLE 10: UPDATED RISK ANALYSIS
    # ==========================================
    story.append(Paragraph("10. Updated Risk Analysis and Mitigation Matrix", styles['H1']))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=8))

    story.append(Paragraph(
        "The project risk register has been actively updated to reflect technical closures achieved across Stages E1 and E2:",
        styles['Body']
    ))

    risk_data = [
        [Paragraph("<b>#</b>", styles['TableHeader']), Paragraph("<b>Risk Description</b>", styles['TableHeader']), Paragraph("<b>Likelihood</b>", styles['TableHeader']), Paragraph("<b>Impact</b>", styles['TableHeader']), Paragraph("<b>Mitigation Strategy Implemented</b>", styles['TableHeader']), Paragraph("<b>Post-Mitigation Status</b>", styles['TableHeader'])],
        [Paragraph("1", styles['TableCellBold']), Paragraph("Insufficient labeled natural-language severity data", styles['TableCell']), Paragraph("High", styles['TableCell']), Paragraph("High", styles['TableCell']), Paragraph("Established clear labeling guidelines; pair-reviewed synthetic and real complaint sentences; utilized BMC dataset for structure only.", styles['TableCell']), Paragraph("Closed / Handled", styles['TableCell'])],
        [Paragraph("2", styles['TableCellBold']), Paragraph("LLM produces invalid category or malformed JSON", styles['TableCell']), Paragraph("Medium", styles['TableCell']), Paragraph("Med", styles['TableCell']), Paragraph("Forced JSON mode with few-shot exemplars; Pydantic schema validation; automatic fallback to 'other' category; full admin override authority.", styles['TableCell']), Paragraph("Mitigated", styles['TableCell'])],
        [Paragraph("3", styles['TableCellBold']), Paragraph("LLM inference latency slows down complaint submission", styles['TableCell']), Paragraph("Medium", styles['TableCell']), Paragraph("High", styles['TableCell']), Paragraph("Decoupled ingestion: FastAPI returns instant 201 ACK in <100ms; LLM executes asynchronously in BackgroundTasks; local Ollama / Groq fallback.", styles['TableCell']), Paragraph("Mitigated", styles['TableCell'])],
        [Paragraph("4", styles['TableCellBold']), Paragraph("False duplicate merges hide distinct civic hazards", styles['TableCell']), Paragraph("Medium", styles['TableCell']), Paragraph("High", styles['TableCell']), Paragraph("Tuned conservative thresholds (100m radius + 0.82 similarity); uncertain matches require explicit human admin confirmation.", styles['TableCell']), Paragraph("Mitigated", styles['TableCell'])],
        [Paragraph("5", styles['TableCellBold']), Paragraph("Priority scores perceived as arbitrary or biased", styles['TableCell']), Paragraph("Medium", styles['TableCell']), Paragraph("High", styles['TableCell']), Paragraph("Published deterministic 5-factor formula; exposed full factor breakdown; audited Location (L) factor to prevent low-reporting area bias.", styles['TableCell']), Paragraph("Mitigated", styles['TableCell'])],
        [Paragraph("6", styles['TableCellBold']), Paragraph("Data privacy breach under India DPDP Act 2023", styles['TableCell']), Paragraph("Low", styles['TableCell']), Paragraph("High", styles['TableCell']), Paragraph("Strict data minimization; explicit consent enforcement; bcrypt password hashing; tagged data sources separating synthetic from user data.", styles['TableCell']), Paragraph("Compliant", styles['TableCell'])],
        [Paragraph("7", styles['TableCellBold']), Paragraph("Spoofed screen photos, blurry captures, or YOLO mismatches", styles['TableCell']), Paragraph("Medium", styles['TableCell']), Paragraph("Low", styles['TableCell']), Paragraph("Deployed Track C v2.1 5-Gate YOLO11 pipeline (FFT moire, YOLO11m, spoof_cls, 4x4 sharpness, 64-bit dHash) + capped 0.05 live-presence / 0.0 absent rule.", styles['TableCell']), Paragraph("Mitigated", styles['TableCell'])],
        [Paragraph("8", styles['TableCellBold']), Paragraph("Scope creep and timeline exhaustion", styles['TableCell']), Paragraph("High", styles['TableCell']), Paragraph("Med", styles['TableCell']), Paragraph("Strict Day-0 Freeze; phased track milestones; Stage E1 core foundation prioritized before Stage E2 pipeline integration.", styles['TableCell']), Paragraph("Controlled", styles['TableCell'])],
        [Paragraph("9", styles['TableCellBold']), Paragraph("Public dataset licensing or schema mismatch issues", styles['TableCell']), Paragraph("Low", styles['TableCell']), Paragraph("Med", styles['TableCell']), Paragraph("Verified open-data licenses for NYC 311, RDD2022, and TACO; built schema translation layers with explicit data_source tags.", styles['TableCell']), Paragraph("Resolved", styles['TableCell'])],
        [Paragraph("10", styles['TableCellBold']), Paragraph("Team integration & cloud hosting cost/availability risks", styles['TableCell']), Paragraph("Medium", styles['TableCell']), Paragraph("Med", styles['TableCell']), Paragraph("Locked Pydantic contracts, centralized 68-test suite (50 pytest + 18 vitest), plus $0 OCI ARM + PostGIS + Caddy + Netlify + UptimeRobot deployment.", styles['TableCell']), Paragraph("Resolved", styles['TableCell'])],
    ]
    r_table = Table(risk_data, colWidths=[20, 115, 45, 35, 225, 80])
    r_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), HEADER_BG),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('INNERGRID', (0,0), (-1,-1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0,0), (-1,-1), 2.5),
        ('BOTTOMPADDING', (0,0), (-1,-1), 2.5),
        ('LEFTPADDING', (0,0), (-1,-1), 4),
        ('RIGHTPADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(r_table)

    story.append(PageBreak())

    # ==========================================
    # DELIVERABLE 11: SCREENSHOTS & DEMO EVIDENCE
    # ==========================================
    story.append(Paragraph("11. Screenshots or Demo Evidence", styles['H1']))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=8))

    story.append(Paragraph(
        "The following screenshots provide authentic technical proof of the live, operational UrbanPulse AI system, "
        "illustrating both the Citizen Portal and the Municipal Administrator Operations Center:",
        styles['Body']
    ))

    # Figure 1: Updated Presence-Aware Citizen Submission Form & Live Capture Gate
    story.append(Paragraph("Figure 11.1: Presence-Aware Citizen Reporting & Live Camera Gate Verification", styles['H2']))
    story.append(Paragraph(
        "Demonstrates the updated Citizen Portal with physical-presence selection (<code>Yes, I am present here</code> vs. "
        "<code>No, I am not present</code>), locked live GPS coordinates (Bennett University / NCR), and real-time Track C "
        "5-Gate camera evidence validation (top: GPS-locked presence form; bottom: Gate rejection feedback prompting clear retake).",
        styles['Body']
    ))
    story.append(fit_image("media_1796049091832_1d3d63f7.jpg", max_width=460, max_height=205))
    story.append(Spacer(1, 6))
    story.append(fit_image("media_1796049084690_26e6ca12.png", max_width=460, max_height=120))
    story.append(Spacer(1, 10))

    # Figure 2: Citizen Progress Tracker
    story.append(Paragraph("Figure 11.2: Citizen Resolution Progress Tracker & Uploaded Evidence Gallery", styles['H2']))
    story.append(Paragraph(
        "Illustrates the citizen tracking view (<code>/track/{report_id}</code>) featuring the dynamic 4-stage resolution stepper "
        "(Completed: Received, Completed: Triaged & clustered, Pending: Dispatched, Pending: Resolved), reverse-geocoded address, "
        "and the 'Your Submitted Complaints' historical list.",
        styles['Body']
    ))
    story.append(fit_image("media_1795380164836_3dbcc3bd.png", max_width=480, max_height=210))

    story.append(PageBreak())

    # Figure 3: Admin Operations Center Overview
    story.append(Paragraph("Figure 11.3: Municipal Operations Center Dashboard & Live Leaflet Map", styles['H2']))
    story.append(Paragraph(
        "Displays the Administrator Operations Center featuring the 5 primary metric cards, high-priority incident feed, "
        "and the live Leaflet map with color-coded severity markers.",
        styles['Body']
    ))
    story.append(fit_image("media_1795380172643_68c4b804.jpg", max_width=480, max_height=210))
    story.append(Spacer(1, 10))

    # Figure 4: Updated Priority Queue with Dual-Mode 6-Factor Breakdown
    story.append(Paragraph("Figure 11.4: Priority Queue Showing Dual-Mode Live Evidence Scoring (+5% Weight)", styles['H2']))
    story.append(Paragraph(
        "Shows the updated Priority Queue (<code>/admin/queue</code>) displaying the live-presence priority breakdown "
        "(<code>0.39S + 0.20R + 0.13T + 0.13L + 0.10E + 0.05I</code>) with the dedicated <b>Live image evidence (I)</b> bar "
        "alongside Override, Triage duplicates, Assign, and Update status controls.",
        styles['Body']
    ))
    story.append(fit_image("media_1795978515506_38bcadda.png", max_width=480, max_height=180))

    story.append(PageBreak())

    # Figure 5: Ticket Inspection Drawer with SOP Brief
    story.append(Paragraph("Figure 11.5: Detailed Ticket Inspection Drawer with RAG SOP Action Brief", styles['H2']))
    story.append(Paragraph(
        "Demonstrates the ticket inspection drawer showing reverse-geocoded address with copy button, exact coordinates, "
        "factor breakdown, attached evidence photos, and the SOP Action Brief generated from municipal guidelines.",
        styles['Body']
    ))
    story.append(fit_image("media_1795374816918_70fb7eba.jpg", max_width=250, max_height=290))
    story.append(Spacer(1, 10))

    # Figure 6: Live Oracle Cloud Production API Health & OpenAPI Swagger
    story.append(Paragraph("Figure 11.6: Live Cloud Production Deployment (OCI HTTPS /api/health & OpenAPI /docs)", styles['H2']))
    story.append(Paragraph(
        "Top: Live production <code>https://130-210-1-206.sslip.io/api/health</code> response confirming PostGIS 3.2 (<code>spatial: true</code>), "
        "Groq <code>llama-3.1-8b-instant</code>, and Track B v2 metrics. Bottom: Live HTTPS FastAPI OpenAPI Swagger UI.",
        styles['Body']
    ))
    story.append(fit_image("media_1796717418704_be61f8e2.jpg", max_width=480, max_height=120))
    story.append(Spacer(1, 6))
    story.append(fit_image("media_1796717438785_11305b4e.png", max_width=220, max_height=260))

    story.append(PageBreak())

    # ==========================================
    # DELIVERABLE 12: WORK COMPLETED & ROADMAP
    # ==========================================
    story.append(Paragraph("12. Statement of Work Completed and Work Remaining", styles['H1']))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=8))

    story.append(Paragraph("12.1 Statement of Work Completed to Date", styles['H2']))
    story.append(Paragraph(
        "As of the current Capstone evaluation milestone, all core engineering tracks and platform integration objectives "
        "have been <b>100% completed, tested, and validated</b>:",
        styles['Body']
    ))

    completed_data = [
        [Paragraph("<b>Engineering Track</b>", styles['TableHeader']), Paragraph("<b>Milestone Deliverable</b>", styles['TableHeader']), Paragraph("<b>Key Artifacts & Verification Status</b>", styles['TableHeader'])],
        [Paragraph("<b>Day-0 Freeze</b>", styles['TableCellBold']), Paragraph("Shared Configuration & Enums", styles['TableCell']), Paragraph("Locked 6 category keys, department routing table, and priority weight config across all tracks.", styles['TableCell'])],
        [Paragraph("<b>Track A</b>", styles['TableCellBold']), Paragraph("LLM Classification & Cloud Client", styles['TableCell']), Paragraph("Implemented <code>llm_client.py</code> supporting Groq <code>llama-3.1-8b-instant</code> & Ollama with Pydantic fallback.", styles['TableCell'])],
        [Paragraph("<b>Track B (v2)</b>", styles['TableCellBold']), Paragraph("Calibrated ML Severity Model", styles['TableCell']), Paragraph("Upgraded to TF-IDF + Calibrated LogReg (<code>severity_pipeline_v2.joblib</code>, 8,466 rows, 97.22% ±1-tier).", styles['TableCell'])],
        [Paragraph("<b>Track C (v2.1)</b>", styles['TableCellBold']), Paragraph("5-Gate YOLO11 Verification", styles['TableCell']), Paragraph("Deployed <code>yolo11s</code> + <code>yolo11m</code> + <code>spoof_cls.pt</code> + FFT moire + dHash anti-spoofing gates.", styles['TableCell'])],
        [Paragraph("<b>Track D</b>", styles['TableCellBold']), Paragraph("Presence-Aware UI & Live Sync", styles['TableCell']), Paragraph("React 18 + Vite portal; live GPS/camera capture, GitHub Pages cross-tab sync, and Netlify live UI.", styles['TableCell'])],
        [Paragraph("<b>Track E (E1/E2)</b>", styles['TableCellBold']), Paragraph("API Gateway & PostGIS Pipeline", styles['TableCell']), Paragraph("PostgreSQL + PostGIS 3.2 schema, 30 MB validation, BackgroundTasks, audit trails, <code>image_hash</code>.", styles['TableCell'])],
        [Paragraph("<b>Track F</b>", styles['TableCellBold']), Paragraph("Geospatial, Priority & RAG", styles['TableCell']), Paragraph("PostGIS + S-BERT deduplication; 5-factor priority engine; DBSCAN hotspots; SOP RAG briefs.", styles['TableCell'])],
        [Paragraph("<b>Cloud Hosting</b>", styles['TableCellBold']), Paragraph("$0 24/7 Production Deployment", styles['TableCell']), Paragraph("Oracle Cloud ARM VM (2 OCPU, 12 GB), Caddy HTTPS (<code>130-210-1-206.sslip.io</code>), Netlify, UptimeRobot.", styles['TableCell'])],
        [Paragraph("<b>System Integration</b>", styles['TableCellBold']), Paragraph("End-to-End Automated Suites", styles['TableCell']), Paragraph("68/68 passing automated tests (50/50 backend pytest + 18/18 frontend vitest); clean builds.", styles['TableCell'])],
    ]
    comp_table = Table(completed_data, colWidths=[110, 150, 260])
    comp_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), HEADER_BG),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('INNERGRID', (0,0), (-1,-1), 0.5, BORDER_COLOR),
        ('TOPPADDING', (0,0), (-1,-1), 3),
        ('BOTTOMPADDING', (0,0), (-1,-1), 3),
        ('LEFTPADDING', (0,0), (-1,-1), 5),
        ('RIGHTPADDING', (0,0), (-1,-1), 5),
    ]))
    story.append(comp_table)
    story.append(Spacer(1, 8))

    story.append(Paragraph("12.2 Statement of Work Remaining for Final Capstone Evaluation", styles['H2']))
    story.append(Paragraph(
        "While the core operational platform and MVP scenarios are fully functional and verified, the following advanced "
        "extensions are scheduled for the final evaluation phase:",
        styles['Body']
    ))
    story.append(Paragraph(
        "1. <b>Multilingual & Indic Language Support:</b> Integrate Hindi and regional Indian language complaint intake "
        "by utilizing multilingual dense embeddings (<code>BAAI/bge-m3</code>) and Indic-tuned LLMs, broadening civic accessibility.",
        styles['Bullet']
    ))
    story.append(Paragraph(
        "2. <b>Voice-Based Complaint Intake Using ASR:</b> Integrate an Automatic Speech Recognition (ASR) module into the "
        "Citizen Portal so residents can record spoken civic grievances directly via microphone—automatically transcribing "
        "voice recordings into structured complaint text routed seamlessly through the existing <code>POST /api/complaints</code> ingestion "
        "and AI triage pipeline to improve accessibility for low-literacy and hands-free users.",
        styles['Bullet']
    ))
    story.append(Paragraph(
        "3. <b>Field Crew Mobile Companion Application (Optimization & Refinement):</b> Core functionality for the lightweight "
        "Progressive Web App (PWA)—including field work-order reception, GPS coordinate navigation, repair photo uploads, "
        "and on-site ticket resolution—has been largely implemented. Remaining work focuses on performance optimization, "
        "resilient offline caching under weak mobile connectivity, image payload compression, and field usability tuning.",
        styles['Bullet']
    ))
    story.append(Paragraph(
        "4. <b>Municipal Ward Pilot & Outcome Validation:</b> Conduct an empirical 14-day live pilot in collaboration with a municipal "
        "ward office in Greater Noida to measure real-world triage latency reduction and validate priority weighting tables against municipal outcomes.",
        styles['Bullet']
    ))
    story.append(Spacer(1, 12))

    # Team Sign-off Table
    sign_data = [
        [
            Paragraph("<b>Project Team Sign-off:</b><br/><br/>"
                      "___________________________<br/>"
                      "<b>Kapil Kumar Bhitoria</b> (E23CSEU1552)<br/><br/>"
                      "___________________________<br/>"
                      "<b>Ayush Mishra</b> (E23CSEU1559)<br/><br/>"
                      "___________________________<br/>"
                      "<b>Animay Jha</b> (E23CSEU1517)", styles['TableCell']),
            Paragraph("<b>Faculty Mentor Verification:</b><br/><br/>"
                      "___________________________<br/>"
                      "<b>Dr. INDRAJEET GUPTA</b><br/>"
                      "Associate Professor<br/>"
                      "School of Computer Science Engineering and Technology<br/>"
                      "Bennett University, Greater Noida", styles['TableCell'])
        ]
    ]
    sign_table = Table(sign_data, colWidths=[260, 260])
    sign_table.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), BG_LIGHT),
        ('BOX', (0,0), (-1,-1), 1, BORDER_COLOR),
        ('LEFTPADDING', (0,0), (-1,-1), 14),
        ('RIGHTPADDING', (0,0), (-1,-1), 14),
        ('TOPPADDING', (0,0), (-1,-1), 10),
        ('BOTTOMPADDING', (0,0), (-1,-1), 10),
    ]))
    story.append(sign_table)

    story.append(Spacer(1, 14))

    # References
    story.append(Paragraph("13. Academic and Technical References", styles['H1']))
    story.append(HRFlowable(width="100%", thickness=1, color=PRIMARY_COLOR, spaceBefore=2, spaceAfter=6))
    refs = [
        "1. Reimers, N., & Gurevych, I. (2019). Sentence-BERT: Sentence embeddings using Siamese BERT-networks. <i>EMNLP-IJCNLP</i>.",
        "2. Redmon, J., Divvala, S., Girshick, R., & Farhadi, A. (2016). You Only Look Once: Unified, real-time object detection. <i>CVPR</i>.",
        "3. Ester, M., Kriegel, H.-P., Sander, J., & Xu, X. (1996). A density-based algorithm for discovering clusters in large spatial databases with noise. <i>KDD</i>.",
        "4. Lewis, P., et al. (2020). Retrieval-augmented generation for knowledge-intensive NLP tasks. <i>NeurIPS</i>.",
        "5. Meta AI. (2024). Introducing Meta Llama 3: The next generation of open language models.",
        "6. Government of India. (2023). The Digital Personal Data Protection Act, 2023. Ministry of Law and Justice.",
        "7. United Nations. (2015). Transforming our World: The 2030 Agenda for Sustainable Development (A/RES/70/1)."
    ]
    for r in refs:
        story.append(Paragraph(r, styles['TableCell']))

    # Build document
    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"SUCCESS: Generated {PDF_PATH} ({os.path.getsize(PDF_PATH)} bytes)")

if __name__ == '__main__':
    build_pdf()
