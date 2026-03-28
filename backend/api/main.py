"""
SafeDeed API — FastAPI application.

Endpoints:
  POST /api/verify          — Start a new property verification
  GET  /api/verify/{id}     — Get report by ID
  GET  /api/verify/{id}/stream — SSE stream for live updates
  GET  /api/states           — List supported states
"""

import asyncio
import json
import logging

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel

from backend.config.site_registry import get_supported_states
from backend.models.report import PropertyInput
from backend.services.orchestrator import (
    start_verification, get_report, get_event_queue, active_reports,
)

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(message)s")

app = FastAPI(title="SafeDeed", description="AI-Powered Property Verification for India")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request Models ────────────────────────────────────────────────────────

class VerifyRequest(BaseModel):
    state: str
    district: str = ""
    city: str = ""
    address: str = ""
    survey_number: str = ""
    owner_name: str = ""
    listing_url: str = ""
    project_name: str = ""
    # KMC-specific fields
    kmc_ward: str = ""
    kmc_street_name: str = ""
    kmc_premises_no: str = ""
    kmc_assessee_no: str = ""
    # WB Registration fields
    wb_reg_year: str = ""
    wb_thana: str = ""
    wb_localbody: str = ""
    # CERSAI-specific fields
    cersai_immovable_category: str = ""
    plot_number: str = ""
    house_flat_number: str = ""
    floor_no: str = ""
    building_name: str = ""
    street_name: str = ""
    pocket: str = ""
    locality_sector: str = ""
    pin_code: str = ""


# ── API Routes ────────────────────────────────────────────────────────────

@app.get("/api/states")
async def list_states():
    """List all supported states."""
    return {"states": get_supported_states()}


@app.post("/api/verify")
async def create_verification(req: VerifyRequest):
    """Start a new property verification."""
    prop_input = PropertyInput(
        state=req.state,
        district=req.district,
        city=req.city,
        address=req.address,
        survey_number=req.survey_number,
        owner_name=req.owner_name,
        listing_url=req.listing_url,
        project_name=req.project_name,
        kmc_ward=req.kmc_ward,
        kmc_street_name=req.kmc_street_name,
        kmc_premises_no=req.kmc_premises_no,
        kmc_assessee_no=req.kmc_assessee_no,
        wb_reg_year=req.wb_reg_year,
        wb_thana=req.wb_thana,
        wb_localbody=req.wb_localbody,
        cersai_immovable_category=req.cersai_immovable_category,
        plot_number=req.plot_number,
        house_flat_number=req.house_flat_number,
        floor_no=req.floor_no,
        building_name=req.building_name,
        street_name=req.street_name,
        pocket=req.pocket,
        locality_sector=req.locality_sector,
        pin_code=req.pin_code,
    )

    report_id = await start_verification(prop_input)
    return {"report_id": report_id, "status": "started"}


@app.get("/api/verify/{report_id}")
async def get_verification(report_id: str):
    """Get a verification report."""
    report = get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail="Report not found")
    return report.to_dict()


@app.get("/api/verify/{report_id}/stream")
async def stream_verification(report_id: str):
    """SSE stream for live verification updates."""
    queue = get_event_queue(report_id)
    if not queue:
        raise HTTPException(status_code=404, detail="Report not found")

    async def event_generator():
        while True:
            try:
                event = await asyncio.wait_for(queue.get(), timeout=120)
                yield f"data: {json.dumps(event)}\n\n"
                if event["type"] == "report_ready":
                    break
            except asyncio.TimeoutError:
                yield f"data: {json.dumps({'type': 'heartbeat'})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@app.get("/api/reports")
async def list_reports():
    """List all completed verification reports (most recent first)."""
    reports = []
    for rid, report in active_reports.items():
        if report.completed_at:
            reports.append({
                "report_id": rid,
                "address": report.property_input.address or "—",
                "owner_name": report.property_input.owner_name or "—",
                "state": report.property_input.state,
                "overall_risk": report.overall_risk.value,
                "confidence_score": getattr(report, "confidence_score", 0),
                "created_at": report.created_at.isoformat(),
            })
    reports.sort(key=lambda r: r["created_at"], reverse=True)
    return {"reports": reports}


# ── Serve Frontend ────────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def serve_frontend():
    """Serve the main dashboard."""
    with open("frontend/templates/index.html") as f:
        return f.read()


# Mount static files
app.mount("/static", StaticFiles(directory="frontend/static"), name="static")
