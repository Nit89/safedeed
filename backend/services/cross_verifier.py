"""
Cross-Portal Verification Engine.

Compares data extracted from MULTIPLE government portals against each other
to find discrepancies that single-portal analysis would miss.

Example: Owner name on land records doesn't match registration deed,
or assessed area on property tax differs from registration — these are
red flags that indicate potential title issues, fraud, or data gaps.
"""

from backend.models.report import AgentResult, RiskFlag, RiskLevel


def cross_verify(agent_results: dict[str, AgentResult], owner_input: str) -> list[RiskFlag]:
    """
    Run cross-portal consistency checks across all completed agent results.

    Returns a list of RiskFlags from cross-verification analysis.
    """
    flags: list[RiskFlag] = []

    # Collect structured data by category
    by_cat: dict[str, dict] = {}
    sources: dict[str, str] = {}
    for aid, ar in agent_results.items():
        if ar.status.value != "completed" or not ar.structured_data:
            continue
        if "__raw__" in ar.structured_data:
            continue
        by_cat[ar.category] = ar.structured_data
        sources[ar.category] = ar.name

    # ── 1. Owner name consistency across portals ──────────────────────
    flags.extend(_check_owner_consistency(by_cat, sources, owner_input))

    # ── 2. Property area consistency ──────────────────────────────────
    flags.extend(_check_area_consistency(by_cat, sources))

    # ── 3. Registration vs Encumbrance cross-check ────────────────────
    flags.extend(_check_registration_vs_encumbrance(by_cat, sources))

    # ── 4. RERA vs Registration cross-check ───────────────────────────
    flags.extend(_check_rera_vs_registration(by_cat, sources))

    # ── 5. Tax status vs Ownership ────────────────────────────────────
    flags.extend(_check_tax_vs_ownership(by_cat, sources))

    return flags


def _normalize_name(name: str) -> str:
    """Normalize a name for fuzzy comparison."""
    if not name:
        return ""
    return " ".join(name.lower().strip().split())


def _names_match(a: str, b: str) -> bool:
    """Fuzzy name match — checks if one name is a substring of the other."""
    na, nb = _normalize_name(a), _normalize_name(b)
    if not na or not nb:
        return True  # Can't compare if either is missing
    # Exact match
    if na == nb:
        return True
    # Substring match (handles "Ram Kumar" vs "Mr. Ram Kumar Singh")
    if na in nb or nb in na:
        return True
    # Token overlap (at least 50% of shorter name tokens appear in longer name)
    tokens_a = set(na.split())
    tokens_b = set(nb.split())
    overlap = tokens_a & tokens_b
    shorter = min(len(tokens_a), len(tokens_b))
    if shorter > 0 and len(overlap) / shorter >= 0.5:
        return True
    return False


def _check_owner_consistency(
    by_cat: dict[str, dict], sources: dict[str, str], owner_input: str
) -> list[RiskFlag]:
    """Compare owner names across land records, registration, and tax portals."""
    flags = []

    # Gather owner names from every available portal
    owner_map: dict[str, list[str]] = {}

    if "land_records" in by_cat:
        names = by_cat["land_records"].get("owner_names") or []
        if names:
            owner_map["land_records"] = [n for n in names if n]

    if "registration" in by_cat:
        buyers = by_cat["registration"].get("buyer_names") or []
        sellers = by_cat["registration"].get("seller_names") or []
        if buyers:
            owner_map["registration_buyer"] = [n for n in buyers if n]
        if sellers:
            owner_map["registration_seller"] = [n for n in sellers if n]

    if "property_tax" in by_cat:
        tax_owner = by_cat["property_tax"].get("property_id") or ""
        assessed_to = by_cat["property_tax"].get("assessed_to") or ""
        if assessed_to:
            owner_map["property_tax"] = [assessed_to]

    # Cross-compare pairs
    categories = list(owner_map.keys())
    for i in range(len(categories)):
        for j in range(i + 1, len(categories)):
            cat_a, cat_b = categories[i], categories[j]
            names_a, names_b = owner_map[cat_a], owner_map[cat_b]

            # Check if ANY name in A matches ANY name in B
            any_match = any(
                _names_match(a, b) for a in names_a for b in names_b
            )

            src_a = sources.get(cat_a.split("_")[0] if "_" in cat_a else cat_a, cat_a)
            src_b = sources.get(cat_b.split("_")[0] if "_" in cat_b else cat_b, cat_b)

            if not any_match:
                flags.append(RiskFlag(
                    level=RiskLevel.DANGER,
                    category="Cross-Verification",
                    title=f"Owner mismatch: {_label(cat_a)} vs {_label(cat_b)}",
                    detail=(
                        f"{_label(cat_a)} shows: {', '.join(names_a)}. "
                        f"{_label(cat_b)} shows: {', '.join(names_b)}. "
                        f"Names don't match — possible title chain gap or fraud."
                    ),
                    source="Cross-Portal Analysis",
                ))
            else:
                flags.append(RiskFlag(
                    level=RiskLevel.SAFE,
                    category="Cross-Verification",
                    title=f"Owner consistent: {_label(cat_a)} ↔ {_label(cat_b)}",
                    detail=f"Owner names match across portals.",
                    source="Cross-Portal Analysis",
                ))

    return flags


def _parse_area_sqft(area_str: str) -> float | None:
    """Try to parse area string into square feet for comparison."""
    if not area_str or not isinstance(area_str, str):
        return None
    area_str = area_str.lower().strip()
    import re
    num_match = re.search(r"[\d,.]+", area_str)
    if not num_match:
        return None
    try:
        value = float(num_match.group().replace(",", ""))
    except ValueError:
        return None

    # Convert to sqft
    if "acre" in area_str:
        return value * 43560
    elif "hectare" in area_str or "ha" in area_str:
        return value * 107639
    elif "sq m" in area_str or "sqm" in area_str or "square meter" in area_str:
        return value * 10.764
    elif "sq yd" in area_str or "sqyd" in area_str or "square yard" in area_str:
        return value * 9
    elif "sq ft" in area_str or "sqft" in area_str or "square feet" in area_str:
        return value
    elif "bigha" in area_str:
        return value * 27000  # Approximate, varies by state
    elif "katha" in area_str or "kattha" in area_str:
        return value * 720  # Bengal katha
    # Default: assume sqft if no unit
    return value


def _check_area_consistency(
    by_cat: dict[str, dict], sources: dict[str, str]
) -> list[RiskFlag]:
    """Compare property area across portals."""
    flags = []
    areas: dict[str, float] = {}

    if "land_records" in by_cat:
        val = _parse_area_sqft(by_cat["land_records"].get("total_area") or "")
        if val:
            areas["Land Records"] = val

    if "registration" in by_cat:
        val = _parse_area_sqft(by_cat["registration"].get("property_description") or "")
        if val:
            areas["Registration Deed"] = val

    if "property_tax" in by_cat:
        val = _parse_area_sqft(by_cat["property_tax"].get("assessed_value") or "")
        if val:
            areas["Property Tax"] = val

    # Compare pairs
    area_sources = list(areas.items())
    for i in range(len(area_sources)):
        for j in range(i + 1, len(area_sources)):
            name_a, val_a = area_sources[i]
            name_b, val_b = area_sources[j]
            if val_a > 0 and val_b > 0:
                diff_pct = abs(val_a - val_b) / max(val_a, val_b) * 100
                if diff_pct > 20:
                    flags.append(RiskFlag(
                        level=RiskLevel.CAUTION,
                        category="Cross-Verification",
                        title=f"Area discrepancy: {name_a} vs {name_b}",
                        detail=(
                            f"{name_a}: ~{val_a:,.0f} sqft, {name_b}: ~{val_b:,.0f} sqft "
                            f"(difference: {diff_pct:.0f}%). May indicate boundary disputes or data errors."
                        ),
                        source="Cross-Portal Analysis",
                    ))

    return flags


def _check_registration_vs_encumbrance(
    by_cat: dict[str, dict], sources: dict[str, str]
) -> list[RiskFlag]:
    """Check if registration deed aligns with encumbrance records."""
    flags = []
    reg = by_cat.get("registration", {})
    ec = by_cat.get("encumbrance", {})

    if not reg or not ec:
        return flags

    # If EC shows active mortgage but registration is a sale deed → seller may not have clear title
    ec_encumbrances = ec.get("encumbrances") or []
    active_mortgages = [
        e for e in ec_encumbrances
        if e.get("status") == "active" and "mortgage" in (e.get("type") or "").lower()
    ]

    deed_type = (reg.get("deed_type") or "").lower()
    if active_mortgages and "sale" in deed_type:
        flags.append(RiskFlag(
            level=RiskLevel.DANGER,
            category="Cross-Verification",
            title="Active mortgage found on property being sold",
            detail=(
                f"Registration shows a sale deed, but EC reveals "
                f"{len(active_mortgages)} active mortgage(s). "
                f"The seller may not have clear title to transfer."
            ),
            source="Cross-Portal Analysis",
        ))

    return flags


def _check_rera_vs_registration(
    by_cat: dict[str, dict], sources: dict[str, str]
) -> list[RiskFlag]:
    """Cross-check RERA project details against registration data."""
    flags = []
    rera = by_cat.get("rera", {})
    reg = by_cat.get("registration", {})

    if not rera or not reg:
        return flags

    # If RERA shows a promoter name but registration shows a different seller
    rera_promoter = _normalize_name(rera.get("promoter_name") or "")
    reg_sellers = [_normalize_name(s) for s in (reg.get("seller_names") or []) if s]

    if rera_promoter and reg_sellers:
        any_match = any(_names_match(rera_promoter, s) for s in reg_sellers)
        if not any_match:
            flags.append(RiskFlag(
                level=RiskLevel.CAUTION,
                category="Cross-Verification",
                title="RERA promoter doesn't match deed seller",
                detail=(
                    f"RERA promoter: '{rera.get('promoter_name') or ''}', "
                    f"Deed seller(s): {', '.join(reg.get('seller_names') or [])}. "
                    f"Could be legitimate (resale) or suspicious."
                ),
                source="Cross-Portal Analysis",
            ))

    return flags


def _check_tax_vs_ownership(
    by_cat: dict[str, dict], sources: dict[str, str]
) -> list[RiskFlag]:
    """Check if tax records are consistent with claimed ownership."""
    flags = []
    tax = by_cat.get("property_tax", {})
    land = by_cat.get("land_records", {})

    if not tax or not land:
        return flags

    # If property tax is overdue and land records show a recent mutation,
    # that's concerning — why didn't the new owner update tax?
    tax_status = (tax.get("payment_status") or "").lower()
    mutations = land.get("mutation_history") or []

    if tax_status == "overdue" and mutations:
        # Check if there's a recent mutation (within last ~2 years text)
        flags.append(RiskFlag(
            level=RiskLevel.CAUTION,
            category="Cross-Verification",
            title="Overdue taxes despite ownership changes",
            detail=(
                "Property tax shows overdue status while land records "
                "indicate ownership mutations. New owners typically settle "
                "tax dues — this may indicate incomplete transfer or disputes."
            ),
            source="Cross-Portal Analysis",
        ))

    return flags


def _label(cat_key: str) -> str:
    """Human-readable label for category keys."""
    labels = {
        "land_records": "Land Records",
        "registration": "Registration",
        "registration_buyer": "Registration (Buyer)",
        "registration_seller": "Registration (Seller)",
        "encumbrance": "Encumbrance",
        "property_tax": "Property Tax",
        "rera": "RERA",
        "cersai": "CERSAI",
        "ecourts": "eCourts",
    }
    return labels.get(cat_key, cat_key)
