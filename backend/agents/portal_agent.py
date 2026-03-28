"""
Government portal agent.

Runs a single TinyFish agent against one government portal (land records,
registration, encumbrance, CERSAI, eCourts, etc.) and returns normalized results.

Includes automatic retry with exponential backoff for transient failures.
"""

import asyncio
import logging
from datetime import datetime

from backend.models.report import AgentResult, AgentStatus
from backend.services.tinyfish_client import tinyfish_client
from backend.services.normalizer import normalize_agent_data

logger = logging.getLogger("safedeed.portal_agent")

MAX_RETRIES = 2
RETRY_DELAYS = [3, 8]  # seconds between retries


async def run_portal_agent(
    agent_config: dict,
    property_context: str,
    search_params: dict,
    on_status=None,
    on_screenshot=None,
    on_live_preview=None,
    on_log=None,
) -> AgentResult:
    """
    Run a single government portal verification agent.

    Args:
        agent_config: From site_registry.get_all_agents_for_state() — has url, instructions, etc.
        property_context: Human-readable description of the property being verified
        search_params: Dict with keys like owner_name, survey_number, district, etc.
        on_status: Callback(agent_id, status_str)
        on_screenshot: Callback(agent_id, base64_image)
        on_log: Callback(agent_id, log_message)

    Returns:
        AgentResult with structured data and risk flags
    """
    agent_id = agent_config["agent_id"]
    result = AgentResult(
        agent_id=agent_id,
        name=agent_config["name"],
        category=agent_config["category"],
        status=AgentStatus.RUNNING,
        started_at=datetime.now(),
    )

    # Notify status
    if on_status:
        await _maybe_await(on_status, agent_id, "running")
    if on_log:
        await _maybe_await(on_log, agent_id, f"Opening {agent_config['name']}...")

    try:
        # ── 1. Build context-specific instructions ────────────────────
        instructions = _build_instructions(agent_config, search_params)

        if on_log:
            await _maybe_await(on_log, agent_id, f"Navigating to {agent_config['url']}")

        # ── Retry loop for transient failures ─────────────────────────
        raw_text = None
        last_error = None
        for attempt in range(1 + MAX_RETRIES):
            try:
                # ── 2. Create TinyFish session ────────────────────────
                session = await tinyfish_client.create_session(agent_config["url"])
                session_id = session["session_id"]

                # ── 3. Run the agent ──────────────────────────────────
                async def handle_screenshot(img):
                    result.screenshots.append(img)
                    if on_screenshot:
                        await _maybe_await(on_screenshot, agent_id, img)

                async def handle_live_preview(preview_url):
                    result.live_preview_url = preview_url
                    if on_live_preview:
                        await _maybe_await(on_live_preview, agent_id, preview_url)

                async def handle_action(action_text):
                    result.logs.append(action_text)
                    if on_log:
                        await _maybe_await(on_log, agent_id, action_text)

                agent_output = await tinyfish_client.run_agent_streaming(
                    session_id=session_id,
                    instructions=instructions,
                    on_screenshot=handle_screenshot,
                    on_streaming_url=handle_live_preview,
                    on_action=handle_action,
                )

                raw_text = agent_output.get("extracted_text", agent_output.get("text", str(agent_output)))
                result.raw_data = raw_text

                # ── 4. Close session ──────────────────────────────────
                await tinyfish_client.close_session(session_id)
                last_error = None
                break  # Success — exit retry loop

            except Exception as retry_err:
                last_error = retry_err
                await tinyfish_client.close_session(session_id) if 'session_id' in dir() else None
                if attempt < MAX_RETRIES:
                    delay = RETRY_DELAYS[attempt]
                    if on_log:
                        await _maybe_await(
                            on_log, agent_id,
                            f"⟳ Attempt {attempt + 1} failed ({retry_err}), retrying in {delay}s..."
                        )
                    await asyncio.sleep(delay)
                else:
                    raise last_error

        if on_log:
            await _maybe_await(on_log, agent_id, "Extracting structured data...")

        # ── 5. Normalize with LLM (or dump raw for inspection) ────────
        result.status = AgentStatus.EXTRACTING
        if on_status:
            await _maybe_await(on_status, agent_id, "extracting")

        from backend.config.settings import settings
        if settings.SKIP_LLM_NORMALIZATION:
            # RAW DATA INSPECTION MODE — LLM is bypassed
            logger.info(
                f"\n{'='*60}\n"
                f"RAW DATA from [{agent_id}] ({agent_config['name']})\n"
                f"{'='*60}\n"
                f"{raw_text}\n"
                f"{'='*60}\n"
            )
            result.structured_data = {"__raw__": raw_text}
        else:
            structured = await normalize_agent_data(
                raw_data=raw_text,
                category=agent_config["category"],
                property_context=property_context,
            )
            result.structured_data = structured

        # ── 6. Mark complete ──────────────────────────────────────────
        result.status = AgentStatus.COMPLETED
        result.completed_at = datetime.now()

        if on_status:
            await _maybe_await(on_status, agent_id, "completed")
        if on_log:
            await _maybe_await(on_log, agent_id, "✓ Verification complete")

    except Exception as e:
        logger.error(f"Agent {agent_id} failed: {e}")
        result.status = AgentStatus.FAILED
        result.error = str(e)
        result.completed_at = datetime.now()

        if on_status:
            await _maybe_await(on_status, agent_id, "failed")
        if on_log:
            await _maybe_await(on_log, agent_id, f"✗ Failed: {e}")

    return result


def _build_instructions(agent_config: dict, search_params: dict) -> str:
    """Build agent instructions with actual search parameters injected."""
    base = agent_config["instructions"]

    # Inject search parameters
    param_text = "\n\nSearch parameters to use:"
    if search_params.get("owner_name"):
        param_text += f"\n- Owner/Seller name: {search_params['owner_name']}"
    if search_params.get("survey_number"):
        param_text += f"\n- Survey/Plot/Khasra number: {search_params['survey_number']}"
    if search_params.get("district"):
        param_text += f"\n- District: {search_params['district']}"
    if search_params.get("city"):
        param_text += f"\n- City: {search_params['city']}"
    if search_params.get("address"):
        param_text += f"\n- Address: {search_params['address']}"
    if search_params.get("project_name"):
        param_text += f"\n- Project name: {search_params['project_name']}"
    # KMC-specific params
    if search_params.get("kmc_ward"):
        param_text += f"\n- KMC Ward: {search_params['kmc_ward']}"
    if search_params.get("kmc_street_name"):
        param_text += f"\n- KMC Street Name: {search_params['kmc_street_name']}"
    if search_params.get("kmc_premises_no"):
        param_text += f"\n- KMC Premises No: {search_params['kmc_premises_no']}"
    if search_params.get("kmc_assessee_no"):
        param_text += f"\n- KMC Assessee No: {search_params['kmc_assessee_no']}"
    # WB Registration params
    if search_params.get("wb_reg_year"):
        param_text += f"\n- Registration Year: {search_params['wb_reg_year']}"
    if search_params.get("wb_thana"):
        param_text += f"\n- Property Thana: {search_params['wb_thana']}"
    if search_params.get("wb_localbody"):
        param_text += f"\n- Local Body: {search_params['wb_localbody']}"
    # CERSAI-specific params
    if search_params.get("cersai_immovable_category"):
        param_text += f"\n- Immovable Category: {search_params['cersai_immovable_category']}"
    if search_params.get("plot_number"):
        param_text += f"\n- Plot Number: {search_params['plot_number']}"
    if search_params.get("house_flat_number"):
        param_text += f"\n- House/Flat Number: {search_params['house_flat_number']}"
    if search_params.get("floor_no"):
        param_text += f"\n- Floor No: {search_params['floor_no']}"
    if search_params.get("building_name"):
        param_text += f"\n- Building/Tower Name: {search_params['building_name']}"
    if search_params.get("street_name"):
        param_text += f"\n- Street Name/Number: {search_params['street_name']}"
    if search_params.get("pocket"):
        param_text += f"\n- Pocket: {search_params['pocket']}"
    if search_params.get("locality_sector"):
        param_text += f"\n- Locality/Sector: {search_params['locality_sector']}"
    if search_params.get("pin_code"):
        param_text += f"\n- Pin Code: {search_params['pin_code']}"

    param_text += (
        "\n\nExtract ALL visible data from the results. Return the full text content."
        "\n\nGENERAL RULES (follow strictly):"
        "\n- If a CAPTCHA is required, attempt it at most 3 times. After 3 failures, STOP."
        "\n- If no results are found after a successful form submission, STOP immediately. Do NOT retry with different parameters or districts."
        "\n- Complete your task as fast as possible. Do not loop or retry endlessly."
    )

    return base + param_text


import asyncio

async def _maybe_await(fn, *args):
    """Call fn, await if coroutine."""
    r = fn(*args)
    if asyncio.iscoroutine(r):
        await r
