"""
Orchestrator — the brain of SafeDeed.

Coordinates the full verification flow:
  1. Accept property input (or listing URL)
  2. Determine which agents to launch based on state
  3. Launch all agents in parallel via TinyFish
  4. Collect results, normalize data, score risk
  5. Stream updates to the frontend via SSE
"""

import asyncio
import json
import logging
import uuid
from datetime import datetime

from backend.models.report import (
    AgentResult, AgentStatus, PropertyInput, VerificationReport,
)
from backend.config.site_registry import get_all_agents_for_state
from backend.agents.portal_agent import run_portal_agent
from backend.agents.listing_scraper import scrape_listing
from backend.services.risk_scorer import score_report
from backend.services.normalizer import generate_narrative_summary

logger = logging.getLogger("safedeed.orchestrator")

# In-memory store for active reports (use DB in production)
active_reports: dict[str, VerificationReport] = {}

# SSE event queues per report (for streaming to frontend)
event_queues: dict[str, asyncio.Queue] = {}


async def start_verification(prop_input: PropertyInput) -> str:
    """
    Start a new property verification.

    Returns report_id. The verification runs in background;
    frontend connects via SSE to get live updates.
    """
    report_id = str(uuid.uuid4())[:12]

    report = VerificationReport(
        report_id=report_id,
        property_input=prop_input,
    )
    active_reports[report_id] = report
    event_queues[report_id] = asyncio.Queue()

    # Launch verification in background
    asyncio.create_task(_run_verification(report))

    return report_id


async def _run_verification(report: VerificationReport):
    """Run all agents in parallel and assemble the report."""
    report_id = report.report_id
    prop = report.property_input
    queue = event_queues[report_id]

    # ── Step 1: If listing URL provided, scrape it first ──────────
    if prop.listing_url:
        await _emit(queue, "agent_log", {"agent": "scraper", "message": "Scraping listing URL..."})

        async def _scraper_log(agent_id, message):
            await _emit(queue, "agent_log", {"agent": agent_id, "message": message})

        listing_data = await scrape_listing(prop.listing_url, on_log=_scraper_log)

        if listing_data["success"]:
            data = listing_data["data"]
            if "__raw__" not in data:
                # Fill in missing property details from listing
                if not prop.address and data.get("address"):
                    prop.address = data["address"]
                if not prop.owner_name and data.get("owner_name"):
                    prop.owner_name = data["owner_name"]
                if not prop.district and data.get("district"):
                    prop.district = data["district"]
                if not prop.city and data.get("city"):
                    prop.city = data["city"]
                if not prop.survey_number and data.get("survey_number"):
                    prop.survey_number = data["survey_number"]
                if not prop.project_name and data.get("project_name"):
                    prop.project_name = data["project_name"]
                if not prop.state and data.get("state"):
                    prop.state = data["state"]

                filled = [k for k in ("address","owner_name","district","city","survey_number","project_name","state") if getattr(prop, k, None)]
                await _emit(queue, "agent_log", {"agent": "scraper", "message": f"Auto-filled fields from listing: {', '.join(filled)}"})

            await _emit(queue, "listing_scraped", {"data": data})
        else:
            await _emit(queue, "agent_log", {"agent": "scraper", "message": f"Scraping failed: {listing_data.get('error', 'unknown')}"})

    # ── Step 2: Get agents for this state ─────────────────────────
    agent_configs = get_all_agents_for_state(prop.state)
    if not agent_configs:
        await _emit(queue, "error", {"message": f"State '{prop.state}' not supported yet"})
        return

    # Initialize agent results
    for config in agent_configs:
        report.agent_results[config["agent_id"]] = AgentResult(
            agent_id=config["agent_id"],
            name=config["name"],
            category=config["category"],
        )

    await _emit(queue, "agents_initialized", {
        "agents": [
            {"id": c["agent_id"], "name": c["name"], "category": c["category"]}
            for c in agent_configs
        ]
    })

    # ── Step 3: Build search parameters ───────────────────────────
    search_params = {
        "owner_name": prop.owner_name,
        "survey_number": prop.survey_number,
        "district": prop.district,
        "city": prop.city,
        "address": prop.address,
        "project_name": prop.project_name,
        # KMC-specific
        "kmc_ward": prop.kmc_ward,
        "kmc_street_name": prop.kmc_street_name,
        "kmc_premises_no": prop.kmc_premises_no,
        "kmc_assessee_no": prop.kmc_assessee_no,
        # WB Registration-specific
        "wb_reg_year": prop.wb_reg_year,
        "wb_thana": prop.wb_thana,
        "wb_localbody": prop.wb_localbody,
        # CERSAI-specific
        "cersai_immovable_category": prop.cersai_immovable_category,
        "plot_number": prop.plot_number,
        "house_flat_number": prop.house_flat_number,
        "floor_no": prop.floor_no,
        "building_name": prop.building_name,
        "street_name": prop.street_name,
        "pocket": prop.pocket,
        "locality_sector": prop.locality_sector,
        "pin_code": prop.pin_code,
    }

    property_context = (
        f"Property at {prop.address or 'N/A'}, "
        f"District: {prop.district or 'N/A'}, "
        f"State: {prop.state}, "
        f"Survey/Plot: {prop.survey_number or 'N/A'}, "
        f"Owner: {prop.owner_name or 'N/A'}"
    )

    # ── Step 4: Launch ALL agents in parallel ─────────────────────
    async def run_single_agent(config):
        async def on_status(agent_id, status_str):
            await _emit(queue, "agent_status", {"agent": agent_id, "status": status_str})

        async def on_screenshot(agent_id, image):
            await _emit(queue, "screenshot", {"agent": agent_id, "image": image})

        async def on_live_preview(agent_id, url):
            await _emit(queue, "live_preview", {"agent": agent_id, "url": url})

        async def on_log(agent_id, message):
            await _emit(queue, "agent_log", {"agent": agent_id, "message": message})

        result = await run_portal_agent(
            agent_config=config,
            property_context=property_context,
            search_params=search_params,
            on_status=on_status,
            on_screenshot=on_screenshot,
            on_live_preview=on_live_preview,
            on_log=on_log,
        )

        # Update report
        report.agent_results[config["agent_id"]] = result

        # Emit result
        await _emit(queue, "agent_complete", {
            "agent": config["agent_id"],
            "status": result.status.value,
            "data": result.structured_data,
            "error": result.error,
        })

        return result

    # Run all agents concurrently
    await asyncio.gather(
        *[run_single_agent(config) for config in agent_configs],
        return_exceptions=True,
    )

    # ── Step 5: Score risks ───────────────────────────────────────
    report = score_report(report)
    report.completed_at = datetime.now()

    # ── Step 6: Generate AI narrative summary ─────────────────────
    try:
        report_data = report.to_dict()
        summary = await generate_narrative_summary(report_data)
        report.narrative_summary = summary
    except Exception as e:
        logger.warning(f"Narrative summary failed: {e}")

    active_reports[report_id] = report

    # ── Step 7: Emit final report ─────────────────────────────────
    await _emit(queue, "report_ready", report.to_dict())


async def _emit(queue: asyncio.Queue, event_type: str, data: dict):
    """Push an SSE event to the queue."""
    await queue.put({"type": event_type, "data": data})


def get_report(report_id: str) -> VerificationReport | None:
    """Get a report by ID."""
    return active_reports.get(report_id)


def get_event_queue(report_id: str) -> asyncio.Queue | None:
    """Get the SSE event queue for a report."""
    return event_queues.get(report_id)
