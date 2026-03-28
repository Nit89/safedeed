"""
LLM-based data normalizer.

Takes raw text/HTML scraped by TinyFish agents from government portals
and extracts structured data using an LLM.
"""

import json
import logging

import httpx

from backend.config.settings import settings

logger = logging.getLogger("safedeed.normalizer")

# ── Schemas for each agent category ──────────────────────────────────────

EXTRACTION_SCHEMAS = {
    "listing": {
        "address": "string — full property address",
        "locality": "string or null",
        "city": "string or null",
        "state": "string or null",
        "pincode": "string or null",
        "district": "string or null",
        "owner_name": "string — seller / owner / broker name or null",
        "price": "string — asking price in INR or null",
        "price_per_sqft": "string or null",
        "area": "string with unit (e.g., '1200 sq ft') or null",
        "bedrooms": "number or null",
        "bathrooms": "number or null",
        "floor": "string or null",
        "facing": "string or null",
        "property_type": "string (apartment / villa / plot / commercial / residential) or null",
        "project_name": "string — builder project or society name or null",
        "survey_number": "string — survey / plot / khasra number if mentioned, or null",
        "description": "string — listing description text (first 500 chars)",
    },
    "land_records": {
        "owner_names": ["string — current owner(s)"],
        "survey_number": "string",
        "khatian_number": "string or null",
        "total_area": "string with unit (e.g., '2.5 acres')",
        "land_type": "string (agricultural / non-agricultural / residential / commercial)",
        "mutation_history": [
            {"date": "string", "from": "string", "to": "string", "type": "string"}
        ],
        "additional_notes": "string",
    },
    "registration": {
        "deed_number": "string",
        "deed_type": "string (sale deed / gift deed / mortgage deed / etc.)",
        "execution_date": "string",
        "registration_date": "string",
        "seller_names": ["string"],
        "buyer_names": ["string"],
        "consideration_amount": "string (amount in INR)",
        "stamp_duty_paid": "string",
        "property_description": "string",
    },
    "encumbrance": {
        "encumbrances": [
            {
                "type": "string (mortgage / sale / gift / lien / partition)",
                "date": "string",
                "parties": "string",
                "amount": "string or null",
                "status": "string (active / discharged / cleared)",
            }
        ],
        "is_clear": "boolean — true if no active encumbrances",
    },
    "property_tax": {
        "property_id": "string",
        "assessed_value": "string",
        "tax_amount_due": "string",
        "payment_status": "string (paid / partially paid / overdue / unknown)",
        "last_payment_date": "string or null",
        "outstanding_dues": "string",
    },
    "cersai": {
        "security_interests": [
            {
                "creditor_name": "string (bank/financial institution)",
                "registration_date": "string",
                "type": "string (mortgage / charge / etc.)",
                "amount": "string or null",
                "status": "string (active / satisfied)",
            }
        ],
        "has_active_interest": "boolean",
    },
    "ecourts": {
        "cases": [
            {
                "case_number": "string",
                "case_type": "string",
                "filing_date": "string",
                "status": "string (pending / disposed / appealed)",
                "court": "string",
                "next_hearing": "string or null",
                "parties": "string",
                "is_property_dispute": "boolean",
            }
        ],
        "has_active_disputes": "boolean",
    },
    "rera": {
        "rera_number": "string or null",
        "project_name": "string",
        "promoter_name": "string",
        "registration_status": "string (registered / expired / not found)",
        "completion_date": "string or null",
        "complaints_count": "number or null",
    },
}


async def normalize_agent_data(raw_data: str, category: str, property_context: str) -> dict:
    """
    Use LLM to extract structured data from raw scraped output.

    Args:
        raw_data: Raw text from the government portal (scraped by TinyFish)
        category: Agent category (land_records, registration, etc.)
        property_context: Description of what we're searching for

    Returns:
        Structured dictionary matching the schema for this category
    """
    schema = EXTRACTION_SCHEMAS.get(category, {})
    if not schema:
        return {"raw": raw_data}

    prompt = f"""You are a property verification data extractor for Indian real estate.

CONTEXT: We are verifying a property with these details:
{property_context}

TASK: Extract structured data from the following government portal output.
Only extract information that is ACTUALLY PRESENT in the data. 
If a field is not found, set it to null.
Do NOT hallucinate or invent data.

RAW DATA FROM GOVERNMENT PORTAL:
---
{raw_data[:8000]}
---

Return a JSON object matching this schema:
{json.dumps(schema, indent=2)}

Return ONLY valid JSON. No explanations."""

    provider = settings.LLM_PROVIDER.lower()

    try:
        if provider == "ollama":
            return await _call_ollama(prompt, category, raw_data)
        elif provider == "huggingface":
            return await _call_huggingface(prompt, category, raw_data)
        elif provider == "groq":
            return await _call_groq(prompt, category, raw_data)
        else:
            return await _call_openai(prompt, category, raw_data)
    except Exception as e:
        logger.error(f"LLM normalization failed for {category}: {e}")
        return {"error": str(e), "raw_preview": raw_data[:500]}


async def _call_openai(prompt: str, category: str, raw_data: str) -> dict:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.OPENAI_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": 0,
            },
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        return json.loads(content)


async def _call_ollama(prompt: str, category: str, raw_data: str) -> dict:
    """
    Call local Ollama server (must be running: `ollama serve`).
    Install model first: `ollama pull llama3`
    """
    async with httpx.AsyncClient(timeout=120) as client:
        resp = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": settings.OLLAMA_MODEL,
                "prompt": prompt,
                "stream": False,
                "format": "json",
                "options": {"temperature": 0},
            },
        )
        resp.raise_for_status()
        text = resp.json()["response"]
        # Extract JSON from response
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end > start:
            return json.loads(text[start:end])
        return {"error": "No JSON in Ollama response", "raw_preview": raw_data[:500]}


async def _call_huggingface(prompt: str, category: str, raw_data: str) -> dict:
    """
    Call Hugging Face Inference API (free tier, rate-limited).
    Get a free token at: https://huggingface.co/settings/tokens
    """
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            f"https://router.huggingface.co/models/{settings.HF_MODEL}",
            headers={
                "Authorization": f"Bearer {settings.HF_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "inputs": prompt,
                "parameters": {"max_new_tokens": 1024, "temperature": 0.01, "return_full_text": False},
            },
        )
        resp.raise_for_status()
        result = resp.json()
        # HF returns [{"generated_text": "..."}]
        text = result[0]["generated_text"] if isinstance(result, list) else str(result)
        start = text.find("{")
        end = text.rfind("}") + 1
        if start != -1 and end > start:
            return json.loads(text[start:end])
        return {"error": "No JSON in HuggingFace response", "raw_preview": raw_data[:500]}


async def _call_groq(prompt: str, category: str, raw_data: str) -> dict:
    """
    Call Groq API (free tier — fast inference via llama-3.3-70b-versatile).
    Get a free API key at: https://console.groq.com
    """
    async with httpx.AsyncClient(timeout=60) as client:
        resp = await client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.GROQ_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "response_format": {"type": "json_object"},
                "temperature": 0,
            },
        )
        resp.raise_for_status()
        content = resp.json()["choices"][0]["message"]["content"]
        return json.loads(content)


# ── AI Narrative Summary ──────────────────────────────────────────────────

async def generate_narrative_summary(report_dict: dict) -> str:
    """
    Generate a human-readable narrative summary of the verification report.

    Uses the LLM to create a 3-5 sentence plain-English summary of findings,
    suitable for a non-technical property buyer.
    """
    if settings.SKIP_LLM_NORMALIZATION:
        return ""

    # Build a compact representation of the report for the LLM
    prop = report_dict.get("property", {})
    risk_flags = report_dict.get("risk_flags", [])
    overall = report_dict.get("overall_risk", "unknown")

    flags_text = ""
    for f in risk_flags:
        flags_text += f"- [{f['level'].upper()}] {f['title']}: {f['detail']}\n"

    if not flags_text:
        flags_text = "No risk flags generated."

    agents_summary = ""
    for aid, agent in report_dict.get("agents", {}).items():
        st = agent.get("status", "unknown")
        agents_summary += f"- {agent['name']} ({agent['category']}): {st}\n"

    prompt = f"""You are a property due diligence expert writing a summary for an Indian property buyer.

PROPERTY: {prop.get('address', 'N/A')}, District: {prop.get('district', 'N/A')}, Owner: {prop.get('owner_name', 'N/A')}
OVERALL RISK: {overall.upper()}

RISK FLAGS:
{flags_text}

AGENTS RUN:
{agents_summary}

Write a concise 3-5 sentence plain-English summary for the buyer:
- Lead with the overall risk verdict
- Explain the key findings in simple language (no jargon)
- If there are DANGER flags, emphasize what the buyer must do
- If all is safe, confirm it clearly
- End with one actionable recommendation

Write ONLY the summary paragraph. No JSON, no bullet points, no headings."""

    provider = settings.LLM_PROVIDER.lower()

    try:
        if provider == "groq":
            return await _call_summary_groq(prompt)
        elif provider == "openai":
            return await _call_summary_openai(prompt)
        else:
            return await _call_summary_groq(prompt)
    except Exception as e:
        logger.error(f"Narrative summary generation failed: {e}")
        return ""


async def _call_summary_groq(prompt: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.GROQ_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.GROQ_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.3,
                "max_tokens": 300,
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()


async def _call_summary_openai(prompt: str) -> str:
    async with httpx.AsyncClient(timeout=30) as client:
        resp = await client.post(
            "https://api.openai.com/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {settings.OPENAI_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": settings.OPENAI_MODEL,
                "messages": [{"role": "user", "content": prompt}],
                "temperature": 0.3,
                "max_tokens": 300,
            },
        )
        resp.raise_for_status()
        return resp.json()["choices"][0]["message"]["content"].strip()
