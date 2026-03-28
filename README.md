# 🛡️ SafeDeed — AI-Powered Property Verification for India

**SafeDeed** uses AI web agents (powered by TinyFish) to verify any property across India by navigating real government portals — land records, registration offices, CERSAI, eCourts, and more.

---

## The Problem

Before buying property in India, you SHOULD verify:
- Does the seller actually own it? (Land records)
- Are there existing loans/mortgages? (CERSAI)
- Any encumbrances — previous sales, gifts, liens? (Encumbrance Certificate)
- Any pending court cases? (eCourts)
- Is the property tax paid? (Municipal portal)
- Is the project RERA registered? (State RERA)

This means navigating **5-7 different government websites**, each with terrible UIs, CAPTCHAs, session timeouts, and completely different interfaces per state. Nobody does all these checks. Fraud thrives.

**SafeDeed automates all of it.** One form → 6+ AI agents → complete verification report.

---

## How It Works

```
User Input (address / owner / listing URL)
        │
        ▼
┌─────────────────┐
│   Orchestrator   │ → Determines state → picks correct portals
└────────┬────────┘
         │
    ┌────┼────┬────┬────┬────┬────┐
    ▼    ▼    ▼    ▼    ▼    ▼    ▼     ← TinyFish agents (parallel)
  Land  Deed  EC  CERSAI eCourts Tax  RERA
  Records Search     Lien  Cases      Check
    │    │    │    │    │    │    │
    └────┼────┴────┴────┴────┴────┘
         │
    ┌────┴─────┐
    │ LLM Data  │ → GPT-4o extracts structured data from raw HTML
    │ Normalizer│
    └────┬─────┘
         │
    ┌────┴─────┐
    │   Risk    │ → Flags: owner mismatch, active mortgage, court case, etc.
    │  Scorer   │
    └────┬─────┘
         │
    ┌────┴─────┐
    │ Dashboard │ → Live agent status + final report with risk flags
    └──────────┘
```

---

## Supported States (13 states)

| State | Land Records | Registration | EC | RERA |
|-------|-------------|-------------|-----|------|
| West Bengal | Banglarbhumi | WB Registration | ✓ | WBHIRA |
| Maharashtra | Mahabhulekh | IGR Maharashtra | ✓ | MahaRERA |
| Karnataka | Bhoomi | Kaveri Online | ✓ | K-RERA |
| Tamil Nadu | Patta/Chitta | TNREGINET | ✓ | TN-RERA |
| Delhi | Revenue Dept | DORIS | ✓ | Delhi RERA |
| Uttar Pradesh | UP Bhulekh | IGRSUP | ✓ | UP-RERA |
| Rajasthan | Apna Khata | E-Panjiyan | ✓ | Raj-RERA |
| Telangana | Dharani | CARD | ✓ | TS-RERA |
| Andhra Pradesh | Meebhoomi | AP CARD | ✓ | AP-RERA |
| Gujarat | AnyRoR | GARVI | ✓ | GujRERA |
| Kerala | E-Rekha | PEARL | ✓ | K-RERA |
| Madhya Pradesh | MP Bhulekh | SAMPADA | ✓ | MP-RERA |
| Punjab | PLRS | PRISM | ✓ | Pb-RERA |
| Haryana | Jamabandi | HARIS | ✓ | H-RERA |

Plus **national portals** for all states: CERSAI (lien check) + eCourts (court cases)

---

## Project Structure

```
safedeed/
├── run.py                          ← Start the server
├── requirements.txt
├── .env.example                    ← Copy to .env with your API keys
│
├── backend/
│   ├── config/
│   │   ├── settings.py             ← App config from environment
│   │   └── site_registry.py        ← State-wise portal URLs + instructions
│   │
│   ├── models/
│   │   └── report.py               ← Data classes: Report, AgentResult, RiskFlag
│   │
│   ├── agents/
│   │   ├── portal_agent.py         ← Runs one TinyFish agent on one government portal
│   │   └── listing_scraper.py      ← Scrapes 99acres/MagicBricks listing URL
│   │
│   ├── services/
│   │   ├── tinyfish_client.py      ← TinyFish API wrapper
│   │   ├── normalizer.py           ← LLM-based data extraction (GPT-4o)
│   │   ├── risk_scorer.py          ← Risk flag generation logic
│   │   └── orchestrator.py         ← Launches parallel agents, assembles report
│   │
│   └── api/
│       └── main.py                 ← FastAPI app with endpoints
│
└── frontend/
    ├── templates/
    │   └── index.html              ← Main dashboard page
    └── static/
        ├── css/style.css           ← Dark theme UI
        └── js/app.js               ← SSE client, agent grid, report renderer
```

---

## Quick Start

### 1. Clone & install

```bash
cd safedeed
pip install -r requirements.txt
```

### 2. Configure API keys

```bash
cp .env.example .env
# Edit .env with your TinyFish and OpenAI API keys
```

### 3. Run

```bash
python run.py
```

Open http://localhost:8000 in your browser.

### 4. Verify a property

1. Select a state (e.g., West Bengal)
2. Enter the seller's name and/or survey number
3. Optionally paste a 99acres listing URL
4. Click **Verify Property**
5. Watch AI agents navigate government portals in real-time
6. Get your verification report with risk flags

---

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| `GET` | `/api/states` | List supported states |
| `POST` | `/api/verify` | Start a new verification |
| `GET` | `/api/verify/{id}` | Get report by ID |
| `GET` | `/api/verify/{id}/stream` | SSE stream for live updates |

### POST /api/verify — Request body

```json
{
    "state": "west_bengal",
    "district": "Kolkata",
    "owner_name": "Rajesh Kumar",
    "survey_number": "RS-123",
    "address": "45 Park Street, Kolkata",
    "listing_url": "",
    "project_name": ""
}
```

---

## Complete Flow — Step by Step

```
 USER                          SAFEDEED                      GOVERNMENT SITES
  │                               │                               │
  │  1. Enter property details    │                               │
  │  ──────────────────────────►  │                               │
  │                               │                               │
  │  2. POST /api/verify          │                               │
  │  ──────────────────────────►  │                               │
  │                               │  3. Launch 6+ TinyFish agents │
  │                               │  ─────────────────────────►   │
  │                               │     (all in parallel)         │
  │                               │                               │
  │  4. Connect SSE stream        │     Agent 1: Land Records     │
  │  ◄─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─ ─   │     Agent 2: Deed Search      │
  │  Live: "Agent 1 running..."   │     Agent 3: EC Search         │
  │  Live: screenshot from agent  │     Agent 4: CERSAI            │
  │  Live: "Agent 2 running..."   │     Agent 5: eCourts           │
  │                               │     Agent 6: Property Tax      │
  │                               │                               │
  │                               │  5. Raw data comes back       │
  │                               │  ◄─────────────────────────   │
  │                               │                               │
  │                               │  6. LLM normalizes each       │
  │                               │     raw output → structured   │
  │                               │                               │
  │                               │  7. Risk scorer analyzes      │
  │                               │     all structured data       │
  │                               │                               │
  │  8. Final report with         │                               │
  │     risk flags                │                               │
  │  ◄────────────────────────── │                               │
  │                               │                               │
  │  ✅ Owner matches records     │                               │
  │  ❌ Active mortgage on CERSAI │                               │
  │  ⚠️ Pending court case        │                               │
  │  ✅ Tax is current            │                               │
```

---

## Architecture Decisions

| Decision | Why |
|----------|-----|
| **FastAPI + vanilla JS** | Minimal dependencies, fast to build, no React/npm complexity for hackathon |
| **SSE (not WebSocket)** | Simpler, automatic reconnection, sufficient for one-way streaming |
| **In-memory store** | No database setup needed for demo. Swap to PostgreSQL/Supabase for production |
| **LLM normalization** | Government sites return wildly different formats. GPT-4o handles this reliably |
| **State registry pattern** | Easy to add new states — just add an entry to `site_registry.py` |
| **Parallel agents** | All government checks run simultaneously — total time = slowest single agent |

---

## Adding a New State

Edit `backend/config/site_registry.py` and add an entry:

```python
"new_state_key": {
    "state_name": "Your State",
    "land_records": {
        "name": "Portal Name",
        "url": "https://...",
        "instructions": "How to navigate and search...",
    },
    "registration": { ... },
    "encumbrance": { ... },
    "property_tax": { ... },
    "rera": "https://rera-url...",
},
```

That's it. The orchestrator and frontend automatically pick up new states.

---

## Tech Stack

- **Backend**: Python 3.12 + FastAPI
- **Web Agents**: TinyFish API
- **Data Extraction**: OpenAI GPT-4o
- **Frontend**: Vanilla HTML/CSS/JS (dark theme)
- **Real-time**: Server-Sent Events (SSE)

---

## License

MIT — Built for TinyFish Hackathon 2026
