"""
Data models for SafeDeed verification reports.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum


class AgentStatus(str, Enum):
    QUEUED = "queued"
    RUNNING = "running"
    EXTRACTING = "extracting"
    COMPLETED = "completed"
    FAILED = "failed"


class RiskLevel(str, Enum):
    SAFE = "safe"          # Green — no issues found
    CAUTION = "caution"    # Yellow — minor concerns
    DANGER = "danger"      # Red — serious red flags
    UNKNOWN = "unknown"    # Grey — could not verify


@dataclass
class RiskFlag:
    level: RiskLevel
    category: str          # e.g. "Ownership", "Encumbrance", "Legal", "Tax"
    title: str             # Short label: "Active mortgage found"
    detail: str            # Longer explanation
    source: str            # Which agent/portal found this


@dataclass
class AgentResult:
    agent_id: str
    name: str
    category: str
    status: AgentStatus = AgentStatus.QUEUED
    raw_data: str = ""
    structured_data: dict = field(default_factory=dict)
    risk_flags: list[RiskFlag] = field(default_factory=list)
    screenshots: list[str] = field(default_factory=list)  # base64 images
    live_preview_url: str = ""
    logs: list[str] = field(default_factory=list)
    error: str = ""
    started_at: datetime | None = None
    completed_at: datetime | None = None


@dataclass
class PropertyInput:
    """What the user provides to start a verification."""
    state: str                          # state key from registry
    district: str = ""
    city: str = ""
    address: str = ""
    survey_number: str = ""             # khasra / survey / plot number
    owner_name: str = ""                # seller / current owner name
    listing_url: str = ""               # optional: 99acres / MagicBricks URL
    project_name: str = ""              # for RERA check (under-construction)
    # KMC-specific fields (Kolkata Municipal Corporation)
    kmc_ward: str = ""
    kmc_street_name: str = ""
    kmc_premises_no: str = ""
    kmc_assessee_no: str = ""
    # WB Registration fields (Deed & EC search)
    wb_reg_year: str = ""
    wb_thana: str = ""
    wb_localbody: str = ""
    # CERSAI-specific fields
    cersai_immovable_category: str = ""  # Commercial/Residential/Industrial/Agricultural/Others
    plot_number: str = ""
    house_flat_number: str = ""
    floor_no: str = ""
    building_name: str = ""
    street_name: str = ""
    pocket: str = ""
    locality_sector: str = ""
    pin_code: str = ""


@dataclass
class VerificationReport:
    """The final output of a SafeDeed verification."""
    report_id: str
    property_input: PropertyInput
    agent_results: dict[str, AgentResult] = field(default_factory=dict)
    risk_flags: list[RiskFlag] = field(default_factory=list)
    overall_risk: RiskLevel = RiskLevel.UNKNOWN
    confidence_score: int = 0              # 0-100, how complete/reliable the data is
    narrative_summary: str = ""            # AI-generated plain-English summary
    created_at: datetime = field(default_factory=datetime.now)
    completed_at: datetime | None = None

    def to_dict(self) -> dict:
        """Serialize report for JSON response."""
        return {
            "report_id": self.report_id,
            "property": {
                "state": self.property_input.state,
                "district": self.property_input.district,
                "city": self.property_input.city,
                "address": self.property_input.address,
                "survey_number": self.property_input.survey_number,
                "owner_name": self.property_input.owner_name,
                "listing_url": self.property_input.listing_url,
            },
            "agents": {
                aid: {
                    "name": ar.name,
                    "category": ar.category,
                    "status": ar.status.value,
                    "structured_data": ar.structured_data,
                    "live_preview_url": ar.live_preview_url,
                    "risk_flags": [
                        {"level": f.level.value, "category": f.category,
                         "title": f.title, "detail": f.detail, "source": f.source}
                        for f in ar.risk_flags
                    ],
                    "logs": ar.logs,
                    "error": ar.error,
                }
                for aid, ar in self.agent_results.items()
            },
            "risk_flags": [
                {"level": f.level.value, "category": f.category,
                 "title": f.title, "detail": f.detail, "source": f.source}
                for f in self.risk_flags
            ],
            "overall_risk": self.overall_risk.value,
            "confidence_score": self.confidence_score,
            "narrative_summary": self.narrative_summary,
            "created_at": self.created_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }
