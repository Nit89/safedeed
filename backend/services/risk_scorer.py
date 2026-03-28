"""
Risk scoring engine.

Analyzes structured data from all agents and generates risk flags.
Also runs cross-portal verification for multi-source consistency checks.
"""

from backend.models.report import RiskFlag, RiskLevel, VerificationReport
from backend.services.cross_verifier import cross_verify


def score_report(report: VerificationReport) -> VerificationReport:
    """Analyze all agent results and generate risk flags + overall risk score."""

    all_flags: list[RiskFlag] = []

    for agent_id, result in report.agent_results.items():
        if result.status.value != "completed" or not result.structured_data:
            continue

        data = result.structured_data
        category = result.category

        # Skip scoring when LLM normalization was bypassed (raw inspection mode)
        if "__raw__" in data:
            continue

        # ── Land Records checks ───────────────────────────────────────
        if category == "land_records":
            owners = data.get("owner_names") or []
            input_owner = report.property_input.owner_name.lower().strip()

            if owners and input_owner:
                owner_match = any(input_owner in o.lower() for o in owners)
                if not owner_match:
                    all_flags.append(RiskFlag(
                        level=RiskLevel.DANGER,
                        category="Ownership",
                        title="Owner name mismatch",
                        detail=f"Seller claims to be '{report.property_input.owner_name}' but land records show owner(s): {', '.join(owners)}",
                        source=result.name,
                    ))
                else:
                    all_flags.append(RiskFlag(
                        level=RiskLevel.SAFE,
                        category="Ownership",
                        title="Owner name matches land records",
                        detail=f"Seller name found in official land records.",
                        source=result.name,
                    ))

        # ── Encumbrance checks ────────────────────────────────────────
        elif category == "encumbrance":
            is_clear = data.get("is_clear", True)
            encumbrances = data.get("encumbrances") or []
            active = [e for e in encumbrances if e.get("status") == "active"]

            if not is_clear or active:
                for enc in active:
                    all_flags.append(RiskFlag(
                        level=RiskLevel.DANGER,
                        category="Encumbrance",
                        title=f"Active {enc.get('type', 'encumbrance')} found",
                        detail=f"Registered on {enc.get('date', 'unknown')} — parties: {enc.get('parties', 'unknown')}, amount: {enc.get('amount', 'unknown')}",
                        source=result.name,
                    ))
            else:
                all_flags.append(RiskFlag(
                    level=RiskLevel.SAFE,
                    category="Encumbrance",
                    title="No active encumbrances",
                    detail="Encumbrance certificate is clear.",
                    source=result.name,
                ))

        # ── CERSAI checks ────────────────────────────────────────────
        elif category == "cersai":
            has_interest = data.get("has_active_interest", False)
            interests = data.get("security_interests") or []

            if has_interest:
                for si in interests:
                    if si.get("status") == "active":
                        all_flags.append(RiskFlag(
                            level=RiskLevel.DANGER,
                            category="Lien/Mortgage",
                            title=f"Active security interest — {si.get('creditor_name', 'unknown bank')}",
                            detail=f"Registered: {si.get('registration_date', '?')}, Type: {si.get('type', '?')}, Amount: {si.get('amount', '?')}",
                            source=result.name,
                        ))
            else:
                all_flags.append(RiskFlag(
                    level=RiskLevel.SAFE,
                    category="Lien/Mortgage",
                    title="No security interest on CERSAI",
                    detail="Property is not pledged as security with any financial institution.",
                    source=result.name,
                ))

        # ── Court case checks ─────────────────────────────────────────
        elif category == "ecourts":
            has_disputes = data.get("has_active_disputes", False)
            cases = data.get("cases") or []
            property_cases = [c for c in cases if c.get("is_property_dispute")]

            if has_disputes or property_cases:
                for case in property_cases:
                    all_flags.append(RiskFlag(
                        level=RiskLevel.DANGER,
                        category="Legal",
                        title=f"Property dispute — {case.get('case_type', 'case')}",
                        detail=f"Case {case.get('case_number', '?')}, Filed: {case.get('filing_date', '?')}, Status: {case.get('status', '?')}",
                        source=result.name,
                    ))
            else:
                pending = [c for c in cases if c.get("status") == "pending"]
                if pending:
                    all_flags.append(RiskFlag(
                        level=RiskLevel.CAUTION,
                        category="Legal",
                        title=f"{len(pending)} pending case(s) involving seller",
                        detail="Cases found but not identified as property disputes. Review recommended.",
                        source=result.name,
                    ))
                else:
                    all_flags.append(RiskFlag(
                        level=RiskLevel.SAFE,
                        category="Legal",
                        title="No property disputes found",
                        detail="No active cases found in eCourts.",
                        source=result.name,
                    ))

        # ── Property Tax checks ───────────────────────────────────────
        elif category == "property_tax":
            status = data.get("payment_status", "unknown")
            dues = data.get("outstanding_dues", "0")

            if status == "overdue" or (dues and dues not in ("0", "nil", "null", "")):
                all_flags.append(RiskFlag(
                    level=RiskLevel.CAUTION,
                    category="Tax",
                    title="Property tax overdue",
                    detail=f"Outstanding dues: ₹{dues}. Payment status: {status}",
                    source=result.name,
                ))
            elif status == "paid":
                all_flags.append(RiskFlag(
                    level=RiskLevel.SAFE,
                    category="Tax",
                    title="Property tax is current",
                    detail="All property taxes are paid.",
                    source=result.name,
                ))

        # ── RERA checks ──────────────────────────────────────────────
        elif category == "rera":
            rera_status = data.get("registration_status", "not found")
            if rera_status == "not found" and report.property_input.project_name:
                all_flags.append(RiskFlag(
                    level=RiskLevel.DANGER,
                    category="RERA",
                    title="Project NOT registered with RERA",
                    detail="Under-construction project has no RERA registration. This is illegal under RERA Act.",
                    source=result.name,
                ))
            elif rera_status == "expired":
                all_flags.append(RiskFlag(
                    level=RiskLevel.DANGER,
                    category="RERA",
                    title="RERA registration expired",
                    detail=f"RERA number: {data.get('rera_number', '?')} — registration has expired.",
                    source=result.name,
                ))
            elif rera_status == "registered":
                all_flags.append(RiskFlag(
                    level=RiskLevel.SAFE,
                    category="RERA",
                    title="RERA registered",
                    detail=f"RERA: {data.get('rera_number', '?')}, Completion: {data.get('completion_date', '?')}",
                    source=result.name,
                ))

        # ── Registration / Deed checks ───────────────────────────────
        elif category == "registration":
            _score_registration(data, result.name, report, all_flags)

    # ── Cross-Portal Verification ─────────────────────────────────────
    owner_input = report.property_input.owner_name or ""
    cross_flags = cross_verify(report.agent_results, owner_input)
    all_flags.extend(cross_flags)

    # ── Data completeness flags ───────────────────────────────────────
    _score_completeness(report, all_flags)

    # ── Overall risk calculation ──────────────────────────────────────
    report.risk_flags = all_flags

    danger_count = sum(1 for f in all_flags if f.level == RiskLevel.DANGER)
    caution_count = sum(1 for f in all_flags if f.level == RiskLevel.CAUTION)
    safe_count = sum(1 for f in all_flags if f.level == RiskLevel.SAFE)

    if danger_count > 0:
        report.overall_risk = RiskLevel.DANGER
    elif caution_count > 0:
        report.overall_risk = RiskLevel.CAUTION
    elif safe_count > 0:
        report.overall_risk = RiskLevel.SAFE
    else:
        report.overall_risk = RiskLevel.UNKNOWN

    # ── Compute confidence score ──────────────────────────────────────
    report.confidence_score = _compute_confidence(report)

    return report


def _score_registration(data: dict, source_name: str, report, flags: list):
    """Analyze registration / deed data for red flags."""

    deed_type = (data.get("deed_type") or "").lower()
    consideration = data.get("consideration_amount") or ""
    stamp_duty = data.get("stamp_duty_paid") or ""
    sellers = data.get("seller_names") or []
    buyers = data.get("buyer_names") or []
    exec_date = data.get("execution_date") or ""
    reg_date = data.get("registration_date") or ""

    owner_input = (report.property_input.owner_name or "").lower().strip()

    # Check if seller matches the claimed owner
    if owner_input and sellers:
        seller_match = any(owner_input in s.lower() for s in sellers if s)
        if seller_match:
            flags.append(RiskFlag(
                level=RiskLevel.SAFE,
                category="Registration",
                title="Seller matches claimed owner on deed",
                detail=f"Seller name appears in registration deed.",
                source=source_name,
            ))
        else:
            flags.append(RiskFlag(
                level=RiskLevel.CAUTION,
                category="Registration",
                title="Claimed owner not found as seller on deed",
                detail=(
                    f"Seller '{report.property_input.owner_name}' not found in "
                    f"deed sellers: {', '.join(sellers)}. Could be a resale or name mismatch."
                ),
                source=source_name,
            ))

    # Check for gift deed (may have conditions / contestability)
    if "gift" in deed_type:
        flags.append(RiskFlag(
            level=RiskLevel.CAUTION,
            category="Registration",
            title="Property transferred via Gift Deed",
            detail=(
                "Gift deeds can be contested by legal heirs. "
                "Ensure the gift deed is properly registered and not challenged in court."
            ),
            source=source_name,
        ))

    # Check for power of attorney (GPA) — risky in India
    if "power of attorney" in deed_type or "gpa" in deed_type:
        flags.append(RiskFlag(
            level=RiskLevel.DANGER,
            category="Registration",
            title="Transaction via Power of Attorney (GPA)",
            detail=(
                "GPA-based property transfers are NOT recognized as valid sale "
                "by the Supreme Court of India (Suraj Lamp Industries, 2011). "
                "Insist on a registered sale deed."
            ),
            source=source_name,
        ))

    # Check consideration amount for undervaluation
    if consideration:
        try:
            import re
            nums = re.findall(r"[\d,.]+", str(consideration))
            if nums:
                amount = float(nums[0].replace(",", ""))
                if amount < 100000:  # Less than 1 lakh
                    flags.append(RiskFlag(
                        level=RiskLevel.CAUTION,
                        category="Registration",
                        title="Very low consideration amount on deed",
                        detail=(
                            f"Consideration: ₹{consideration}. Unusually low amounts "
                            f"may indicate stamp duty evasion or benami transaction."
                        ),
                        source=source_name,
                    ))
        except (ValueError, IndexError):
            pass

    # Check if registration date is very old (stale deed)
    if reg_date:
        try:
            from datetime import datetime
            import re
            # Try to parse year from various date formats
            year_match = re.search(r"(19|20)\d{2}", str(reg_date))
            if year_match:
                year = int(year_match.group())
                current_year = datetime.now().year
                if current_year - year > 15:
                    flags.append(RiskFlag(
                        level=RiskLevel.CAUTION,
                        category="Registration",
                        title=f"Registration deed is {current_year - year} years old",
                        detail=(
                            f"Deed registered in {year}. Very old deeds may have "
                            f"subsequent unrecorded transactions. Verify full chain of title."
                        ),
                        source=source_name,
                    ))
        except (ValueError, AttributeError):
            pass

    # If deed data found and no specific flags, mark as safe
    if data.get("deed_number") and not any(
        f.category == "Registration" for f in flags
    ):
        flags.append(RiskFlag(
            level=RiskLevel.SAFE,
            category="Registration",
            title="Registration deed found",
            detail=f"Deed #{data.get('deed_number', '?')}, Type: {data.get('deed_type', '?')}",
            source=source_name,
        ))


def _score_completeness(report, flags: list):
    """Add flags about data completeness — did agents actually return data?"""
    total = len(report.agent_results)
    completed = sum(
        1 for ar in report.agent_results.values()
        if ar.status.value == "completed" and ar.structured_data and "__raw__" not in ar.structured_data
    )
    failed = sum(
        1 for ar in report.agent_results.values()
        if ar.status.value == "failed"
    )

    if total > 0 and failed > 0:
        failed_names = [
            ar.name for ar in report.agent_results.values()
            if ar.status.value == "failed"
        ]
        flags.append(RiskFlag(
            level=RiskLevel.CAUTION,
            category="Data Quality",
            title=f"{failed} of {total} portal(s) could not be verified",
            detail=f"Failed portals: {', '.join(failed_names)}. Results may be incomplete.",
            source="System",
        ))

    if total > 0 and completed == total:
        flags.append(RiskFlag(
            level=RiskLevel.SAFE,
            category="Data Quality",
            title="All portals verified successfully",
            detail=f"All {total} government portals returned data.",
            source="System",
        ))


def _compute_confidence(report) -> int:
    """
    Compute a 0-100 confidence score based on data quality and coverage.

    Higher = more data sources responded with useful data.
    """
    total = len(report.agent_results)
    if total == 0:
        return 0

    completed_with_data = 0
    for ar in report.agent_results.values():
        if ar.status.value == "completed" and ar.structured_data:
            data = ar.structured_data
            if "__raw__" in data or "error" in data:
                continue
            # Count non-null fields
            non_null = sum(
                1 for v in data.values()
                if v is not None and v != "" and v != [] and v != "null"
            )
            if non_null >= 2:  # At least 2 meaningful fields
                completed_with_data += 1

    # Base confidence = coverage ratio
    coverage = completed_with_data / total
    base = int(coverage * 80)  # Max 80 from coverage

    # Bonus for cross-verification flags (more comparisons = more confidence)
    cross_flags = [f for f in report.risk_flags if f.source == "Cross-Portal Analysis"]
    cross_bonus = min(len(cross_flags) * 4, 20)  # Max 20 from cross-verification

    return min(base + cross_bonus, 100)
