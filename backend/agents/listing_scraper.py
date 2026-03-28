"""
Listing scraper agent.

When user provides a 99acres/MagicBricks URL, this agent scrapes the listing
to extract property details (address, seller name, price, area) that feed
into the verification pipeline.
"""

import logging

from backend.config.settings import settings
from backend.services.tinyfish_client import tinyfish_client
from backend.services.normalizer import normalize_agent_data

logger = logging.getLogger("safedeed.listing_scraper")

LISTING_SCHEMA_INSTRUCTIONS = """
Navigate to this property listing page. Extract ALL available information:

1. Property address (full address, locality, city, state, pincode)
2. Seller/owner/broker name and contact
3. Price (asking price, price per sq ft)
4. Property details: area (sq ft / sq m), bedrooms, bathrooms, floor, facing
5. Property type: apartment / villa / plot / commercial
6. Project name (if under-construction or society name)
7. Any mentioned survey number, plot number, or registration details
8. Description text

Return ALL the text content you can see on the page.
"""


async def scrape_listing(listing_url: str, on_log=None) -> dict:
    """
    Scrape a property listing URL and extract structured details.

    Returns dict with keys: address, city, state, owner_name, price,
    area, property_type, project_name, survey_number, raw_text
    """
    try:
        # Create browser session
        session = await tinyfish_client.create_session(listing_url)
        session_id = session["session_id"]

        async def _handle_action(msg):
            if on_log:
                await on_log("scraper", msg)

        # Run agent via SSE streaming (same method the portal agents use)
        result = await tinyfish_client.run_agent_streaming(
            session_id=session_id,
            instructions=LISTING_SCHEMA_INSTRUCTIONS,
            on_action=_handle_action,
        )

        raw_text = result.get("extracted_text", result.get("text", str(result)))

        # Close session
        await tinyfish_client.close_session(session_id)

        logger.info("Listing scraped from %s (%d chars)", listing_url, len(raw_text))

        # Skip LLM if flag is set — just return raw text
        if settings.SKIP_LLM_NORMALIZATION:
            logger.info("SKIP_LLM_NORMALIZATION — returning raw listing data")
            return {
                "success": True,
                "data": {"__raw__": raw_text[:3000]},
                "raw_text": raw_text[:2000],
            }

        # Normalize with LLM
        structured = await normalize_agent_data(
            raw_data=raw_text,
            category="listing",
            property_context=f"Scraping property listing from {listing_url}",
        )

        return {
            "success": True,
            "data": structured,
            "raw_text": raw_text[:2000],
        }

    except Exception as e:
        logger.error(f"Failed to scrape listing {listing_url}: {e}")
        return {
            "success": False,
            "error": str(e),
            "data": {},
        }
