"""
SafeDeed — State-wise Government Portal Registry

Every Indian state has different portals for:
  1. Land Records (ownership, mutation, khatian)
  2. Property Registration (deed search, stamp duty)
  3. Encumbrance Certificate (EC)
  4. Municipal/Property Tax

Plus national-level portals:
  - CERSAI (security interest / lien check)
  - RERA (Real Estate Regulatory Authority)
  - Court records (eCourts / district courts)

This registry maps state → portal URLs + instructions for each agent.
"""

# ─── National-Level Portals (same for all states) ────────────────────────

NATIONAL_PORTALS = {
    # NOTE: CERSAI disabled — requires payment (~₹50-100) per search
    # "cersai": {
    #     "name": "CERSAI — Security Interest Search",
    #     "url": "https://www.cersai.org.in/CERSAI/asstsrch.prg",
    #     ...
    # },
}


# ─── State-Level Portal Registry ─────────────────────────────────────────
#
# Each state entry contains:
#   land_records   — Ownership/khatian/RoR (Record of Rights)
#   registration   — Deed search / stamp duty records
#   encumbrance    — Encumbrance Certificate (EC) portal
#   property_tax   — Municipal corporation property tax
#   rera           — State RERA portal URL
#
# States are added progressively. Start with major ones for hackathon demo.

STATE_PORTALS = {
    "west_bengal": {
        "state_name": "West Bengal",
        #  below working website
        "registration": {
            "name": "WB Registration — Deed Search",
            "url": "https://wbregistration.gov.in/index/Search_By_Name_new.aspx?SearchingFrom=WS",
            "instructions": (
                "Go to WB Registration deed search page. "
                "The form has these fields: "
                "1. First Name (mandatory) — enter the seller/owner's first name. "
                "2. Check 'Search Within Name' checkbox for partial matches. "
                "3. Last Name — enter the seller/owner's last name if known. "
                "4. Year (mandatory) — select the registration year from the dropdown. "
                "5. District Where Registered (mandatory) — select the district from the dropdown. "
                "6. Security Code (mandatory) — read the CAPTCHA image and type the code. "
                "Click Search/Display. "
                "\n\nIMPORTANT RULES: "
                "- You may attempt the CAPTCHA at most 3 times. If it fails 3 times, STOP and report 'CAPTCHA failed after 3 attempts'. "
                "- Only search the SINGLE district provided in search params. Do NOT try other districts. "
                "- If no results appear after a successful form submission, STOP and report 'No records found for the given search criteria'. Do NOT retry with different parameters. "
                "- Do NOT spend more than 60 seconds total on this page. "
                "\nFrom the results extract: deed number, deed type, execution date, "
                "registration date, parties involved (seller and buyer names), "
                "property description, consideration amount, stamp duty paid. "
                "If no results exist, return 'No registration records found'."
            ),
        },
        "encumbrance": {
            "name": "WB Registration — EC Search",
            "url": "https://wbregistration.gov.in/(S(gh5m52paechjk0n3xs1eiu21))/index/Search_By_Property_new.aspx?itype=L",
            "instructions": (
                "Navigate to the WB Registration Encumbrance Certificate (EC) search page. "
                "The form has these fields: "
                "1. Property District (mandatory) — select from the dropdown. "
                "2. Property Thana (mandatory) — select the police station / thana. "
                "3. Localbody (mandatory) — select the local body (municipality/gram panchayat). "
                "4. Year — select the year if known. "
                "5. District where Registered — select the registration district. "
                "6. Choose either 'Road Wise Search' or 'Mouza Wise Search' tab "
                "   depending on whether you have road name or mouza name. "
                "7. Security Code (mandatory) — read the CAPTCHA image and type the code. "
                "   Click the refresh icon if the CAPTCHA is unclear. "
                "Click Search/Submit. "
                "\n\nIMPORTANT RULES: "
                "- You may attempt the CAPTCHA at most 3 times. If it fails 3 times, STOP and report 'CAPTCHA failed after 3 attempts'. "
                "- Only search the SINGLE district provided in search params. Do NOT try other districts. "
                "- If no results appear after a successful submission, STOP and report 'No encumbrance records found'. Do NOT retry with different parameters. "
                "- Do NOT spend more than 60 seconds total on this page. "
                "\nExtract ALL transactions registered against this property — "
                "mortgages, sales, gifts, partitions with deed numbers, dates, and parties. "
                "If no results exist, return 'No encumbrance records found'."
            ),
        },
        "market_value": {
            "name": "WB Registration — Market Value Calculator",
            "url": "https://wbregistration.gov.in/MV/mv_aprt.aspx",
            "instructions": (
                "Navigate to the WB Registration Market Value calculator for apartments/flats. "
                "This page calculates the government market value of a flat/apartment. "
                "You must autonomously fill the form using the provided address and property details. "
                "\n\nSTEP-BY-STEP INSTRUCTIONS: "
                "1. District (mandatory) — select from the dropdown using the District provided in search params. "
                "2. Thana (mandatory) — select using the Property Thana from search params. "
                "3. Local Body (mandatory) — select using the Local Body from search params. "
                "4. Mouza (mandatory) — select the mouza that best matches the address/locality. "
                "5. Road (mandatory) — select the road closest to the property address. "
                "6. Road Zone — select the first available zone. "
                "7. Premises No — enter from address if a premises/holding number is visible. "
                "8. Ward No — skip if not known. "
                "9. Jurisdiction of (mandatory) — select the ADSR that matches the Thana/Local Body area. "
                "10. Municipality (mandatory) — select the municipality matching the Local Body. "
                "11. Plot No (mandatory) — select LR, enter the survey/plot number from search params in the first field, 00000 in the second. "
                "12. Project Name — enter from search params if available, else leave as Not Available. "
                "13. Apartment Type (mandatory) — select 'Flat/Apartment' as the default. "
                "14. Carpet Area (mandatory) — enter 1000 as a reasonable default (sq ft). "
                "15. Covered/Buildup Area (mandatory) — enter 1200 as a reasonable default (sq ft). "
                "16. Super Buildup Area — enter 1500 or leave blank. "
                "17. Use of Flat (mandatory) — select 'Residential'. "
                "18. Floor Type (mandatory) — select 'Marble'. "
                "19. Flat located in which floor (mandatory) — enter 1. "
                "20. Flat No — enter 101 or leave blank. "
                "21. Age of the Flat in years (mandatory) — enter 5. "
                "22. Litigated Property — select No. "
                "23. Is property on Road — select Yes. "
                "24. Width of Approach Road (in feet) — leave blank if not known. "
                "25. Encumbered By Tenant — select No. "
                "26. Is Tenant is a Purchaser — select No. "
                "27. No. of floor in Building (mandatory) — enter 4. "
                "28. Other Amenities — leave unchecked. "
                "29. Type the CAPTCHA characters shown and submit. "
                "\n\nIMPORTANT RULES: "
                "- You may attempt the CAPTCHA at most 3 times. If it fails 3 times, STOP and report 'CAPTCHA failed after 3 attempts'. "
                "- Only use the district/thana/local body provided in search params. Do NOT try other areas. "
                "- If the form cannot be submitted successfully, STOP and report the error. Do NOT endlessly retry. "
                "- Do NOT spend more than 60 seconds total. "
                "\n\nAfter submission, extract the FULL market value result: "
                "government assessed market value amount (in INR), rate per sq ft, "
                "any valuation breakdown or zone-wise rates shown. "
                "This is the key information we need — the government\'s official market valuation for this location."
            ),
        },
        "property_tax": {
            "name": "Kolkata Municipal Corporation",
            "url": "https://www.kmcgov.in/KMCPortal/jsp/EncumbranceCertificate.jsp",
            "instructions": (
                "On the KMC portal, select the Ward number from the dropdown, "
                "then select the Street Name, then select the Premises No, "
                "then select the Assessee No. Click Search/Submit. "
                "Extract ALL data shown: Pending License Fees, "
                "Pending Court Case and License Fees, "
                "Water Supply and Drainage Tax Details, "
                "Property Tax Details, payment status, outstanding dues."
            ),
        },
        "rera": {
            "name": "WBRERA — Registered Projects (HIRA)",
            "url": "https://rera.wb.gov.in/district_project_HIRA.php?dcode=0",
            "instructions": (
                "On the WBRERA Registered Projects page, search for the project by name. "
                "Click on the matching project to open its detail page. "
                "Extract ALL of the following information: "
                "1. Project Status (Under Construction / Completed), Project ID, "
                "Project Completion Date, Extension Completion Date, HIRA Registration No. "
                "2. Highlights: Project Type, Land Area, Basement/Covered/Mechanical Parking. "
                "3. Residential Details: Total Built Up Area, Carpet Area, No. of Apartments. "
                "4. Location: Full address with P.O., P.S., District, Pin. "
                "5. Facilities and Amenities lists. "
                "6. Registered Agents: name and address. "
                "7. Consultants: name, address, type (Contractor/Architect/Structural Engineer). "
                "8. Promoter Details: company name, type, address, district, pincode. "
                "9. Litigations: any past or ongoing litigations. "
                "10. Ongoing and Completed Projects table. "
                "11. Authenticated Legal Documents: Land Title Search Report, "
                "No Encumbrance Certificate, Sanction letters. "
                "Return ALL extracted text."
            ),
        },
    },

    "maharashtra": {
        "state_name": "Maharashtra",
        "land_records": {
            "name": "Mahabhulekh — 7/12 & 8A Extract",
            "url": "https://mahabhulekh.maharashtra.gov.in/",
            "instructions": (
                "Navigate to Mahabhulekh. Select division, district, taluka, village. "
                "Search by survey number or owner name. "
                "Extract 7/12 satbara: owner names, survey number, area, crop details, "
                "mutation entries, and 8A extract showing non-agricultural details."
            ),
        },
        "registration": {
            "name": "IGR Maharashtra — Document Search",
            "url": "https://igrmaharashtra.gov.in/eASR/eASRCommon.aspx",
            "instructions": (
                "Go to IGR Maharashtra. Navigate to 'Index-II' or document search. "
                "Enter district, SRO, year, document number or party name. "
                "Extract: document type, execution date, parties, property details, "
                "market value, stamp duty paid."
            ),
        },
        "encumbrance": {
            "name": "IGR Maharashtra — EC",
            "url": "https://igrmaharashtra.gov.in/",
            "instructions": (
                "Search for Encumbrance Certificate on the IGR portal. "
                "Enter property details — survey number, village, district. "
                "Extract all registered transactions on the property."
            ),
        },
        "property_tax": {
            "name": "MCGM (Mumbai) / PMC (Pune) Property Tax",
            "url": "https://ptaxportal.mcgm.gov.in/",
            "instructions": (
                "Search by property account number or owner name. "
                "Extract: tax assessment, payment history, outstanding dues."
            ),
        },
        "rera": "https://maharera.maharashtra.gov.in/",
    },

    "karnataka": {
        "state_name": "Karnataka",
        "land_records": {
            "name": "Bhoomi — RTC & Mutation",
            "url": "https://landrecords.karnataka.gov.in/service3/",
            "instructions": (
                "Navigate to Bhoomi. Select district, taluk, hobli, village. "
                "Search by survey number or owner name. "
                "Extract RTC (Record of Rights, Tenancy and Crops): "
                "owner name, survey number, extent, land type, mutation history."
            ),
        },
        "registration": {
            "name": "Kaveri — Property Registration",
            "url": "https://kaverionline.karnataka.gov.in/",
            "instructions": (
                "Navigate to Kaveri online. Use 'Document Search' or 'EC'. "
                "Enter SRO, year, and document number or party name. "
                "Extract: registered document details, sale consideration, "
                "stamp duty, parties involved."
            ),
        },
        "encumbrance": {
            "name": "Kaveri — Encumbrance Certificate",
            "url": "https://kaverionline.karnataka.gov.in/",
            "instructions": (
                "Use Kaveri EC search. Enter property details. "
                "Extract all registered transactions, mortgages, and liens."
            ),
        },
        "property_tax": {
            "name": "BBMP Property Tax",
            "url": "https://bbmptax.karnataka.gov.in/",
            "instructions": (
                "Search by owner name or property ID. "
                "Extract: tax assessment, payment status, SAS application number."
            ),
        },
        "rera": "https://rera.karnataka.gov.in/",
    },

    "tamil_nadu": {
        "state_name": "Tamil Nadu",
        "land_records": {
            "name": "Patta & Chitta / FMB",
            "url": "https://eservices.tn.gov.in/eservicesnew/land/chitta_new.html",
            "instructions": (
                "Navigate to TN land records. Select district, taluk, village. "
                "Enter survey number. "
                "Extract: patta number, owner name, survey sub-division, extent, "
                "land classification."
            ),
        },
        "registration": {
            "name": "TNREGINET — Document Search",
            "url": "https://tnreginet.gov.in/portal/",
            "instructions": (
                "Go to TNREGINET. Navigate to 'Encumbrance Certificate' or 'Document Search'. "
                "Enter district, SRO, document number or property details. "
                "Extract: registered document info, sale deed details, parties."
            ),
        },
        "encumbrance": {
            "name": "TNREGINET — EC Search",
            "url": "https://tnreginet.gov.in/portal/",
            "instructions": (
                "Use TNREGINET EC search. Enter property survey number, "
                "district, sub-registrar office. "
                "Extract all encumbrances: mortgages, liens, transfers, dates."
            ),
        },
        "property_tax": {
            "name": "Chennai Corporation / Municipal Tax",
            "url": "https://chennaicorporation.gov.in/online-civic-services/online-payments/property-tax.html",
            "instructions": (
                "Search by zone, division, bill number or owner name. "
                "Extract: tax assessment, payment status, outstanding dues."
            ),
        },
        "rera": "https://www.tnrera.in/",
    },

    "delhi": {
        "state_name": "Delhi",
        "land_records": {
            "name": "Delhi Revenue Department",
            "url": "https://revenue.delhi.gov.in/",
            "instructions": (
                "Navigate to Delhi revenue portal. "
                "Search by khasra number, village name, or owner name. "
                "Extract: ownership record, mutation status, land use type."
            ),
        },
        "registration": {
            "name": "DORIS — Delhi Online Registration",
            "url": "https://doris.delhigovt.nic.in/",
            "instructions": (
                "Navigate to DORIS portal. Use 'Registered Deed Search'. "
                "Enter document number, year, SRO. "
                "Extract: deed type, parties, consideration amount, registration date."
            ),
        },
        "encumbrance": {
            "name": "DORIS — EC",
            "url": "https://doris.delhigovt.nic.in/",
            "instructions": (
                "Search encumbrance certificate. Enter property details. "
                "Extract all recorded transactions and encumbrances."
            ),
        },
        "property_tax": {
            "name": "MCD Property Tax",
            "url": "https://mcdonline.nic.in/",
            "instructions": (
                "Search by property ID or colony name. "
                "Extract: UPIC number, tax assessment, payment status, dues."
            ),
        },
        "rera": "https://rera.delhi.gov.in/",
    },

    "uttar_pradesh": {
        "state_name": "Uttar Pradesh",
        "land_records": {
            "name": "UP Bhulekh — Khatoni/Khasra",
            "url": "https://upbhulekh.gov.in/",
            "instructions": (
                "Navigate to UP Bhulekh. Select district, tehsil, village. "
                "Search by khasra/gata number or owner name. "
                "Extract: khatauni details, owner names, area, land use, mutation entries."
            ),
        },
        "registration": {
            "name": "IGRSUP — Registration Search",
            "url": "https://igrsup.gov.in/igrsup/defaultAction.action",
            "instructions": (
                "Go to IGRSUP portal. Use 'Property Registration' or 'Property Search'. "
                "Enter district, SRO, year, and document number or party name. "
                "Extract: registered deed info, sale amount, stamp duty, parties."
            ),
        },
        "encumbrance": {
            "name": "IGRSUP — EC",
            "url": "https://igrsup.gov.in/igrsup/defaultAction.action",
            "instructions": (
                "Navigate to encumbrance certificate section. "
                "Enter property details. Extract all encumbrances."
            ),
        },
        "property_tax": {
            "name": "Nagar Nigam Property Tax",
            "url": "",  # Varies by city
            "instructions": "Search municipal property tax portal for the relevant city.",
        },
        "rera": "https://www.up-rera.in/",
    },

    "rajasthan": {
        "state_name": "Rajasthan",
        "land_records": {
            "name": "Apna Khata — Jamabandi",
            "url": "https://apnakhata.rajasthan.gov.in/",
            "instructions": (
                "Navigate to Apna Khata. Select district, tehsil, village. "
                "Enter khasra or khata number. "
                "Extract: jamabandi details, owner names, area, land type."
            ),
        },
        "registration": {
            "name": "E-Panjiyan — Rajasthan Registration",
            "url": "https://epanjiyan.rajasthan.gov.in/",
            "instructions": (
                "Navigate to e-Panjiyan. Use property or deed search. "
                "Enter details and extract deed records."
            ),
        },
        "encumbrance": {
            "name": "E-Panjiyan — EC",
            "url": "https://epanjiyan.rajasthan.gov.in/",
            "instructions": "Search for encumbrance certificate using property identifiers.",
        },
        "property_tax": {
            "name": "Urban Local Body Tax",
            "url": "",
            "instructions": "Search relevant municipal corporation tax portal.",
        },
        "rera": "https://rera.rajasthan.gov.in/",
    },

    "telangana": {
        "state_name": "Telangana",
        "land_records": {
            "name": "Dharani — Land Records",
            "url": "https://dharani.telangana.gov.in/",
            "instructions": (
                "Navigate to Dharani portal. Use 'Know Your Land Status'. "
                "Select district, mandal, village. Enter survey number. "
                "Extract: pattadar name, survey number, extent, land nature, "
                "passbook details."
            ),
        },
        "registration": {
            "name": "CARD — Registration Search",
            "url": "https://registration.telangana.gov.in/",
            "instructions": (
                "Navigate to CARD/Telangana registration. "
                "Search by document number, SRO, year, or party name. "
                "Extract: deed details, parties, consideration, stamp duty."
            ),
        },
        "encumbrance": {
            "name": "CARD — EC Search",
            "url": "https://registration.telangana.gov.in/",
            "instructions": (
                "Use EC search. Enter property/document details. "
                "Extract all encumbrances and registered transactions."
            ),
        },
        "property_tax": {
            "name": "GHMC Property Tax",
            "url": "https://onlinepayment.ghmc.gov.in/",
            "instructions": "Search by PTIN or owner name. Extract tax and payment status.",
        },
        "rera": "https://rera.telangana.gov.in/",
    },

    "andhra_pradesh": {
        "state_name": "Andhra Pradesh",
        "land_records": {
            "name": "Meebhoomi — Land Records",
            "url": "https://meebhoomi.ap.gov.in/",
            "instructions": (
                "Navigate to Meebhoomi. Select district, mandal, village. "
                "Search by survey number or Aadhaar. "
                "Extract: 1B (Adangal), owner details, extent, land classification."
            ),
        },
        "registration": {
            "name": "AP Registration — CARD",
            "url": "https://registration.ap.gov.in/",
            "instructions": (
                "Navigate to AP Registration. Search by document number or party name. "
                "Extract deed records, property details, consideration amount."
            ),
        },
        "encumbrance": {
            "name": "AP Registration — EC",
            "url": "https://registration.ap.gov.in/",
            "instructions": "Search for EC. Enter property survey number and SRO details.",
        },
        "property_tax": {
            "name": "Municipal Property Tax",
            "url": "",
            "instructions": "Search relevant municipal corporation tax portal.",
        },
        "rera": "https://rera.ap.gov.in/",
    },

    "gujarat": {
        "state_name": "Gujarat",
        "land_records": {
            "name": "AnyRoR — Gujarat Land Records",
            "url": "https://anyror.gujarat.gov.in/",
            "instructions": (
                "Navigate to AnyRoR. Select district, taluka, village. "
                "Choose 'Rural' or 'Urban'. Enter survey number or owner name. "
                "Extract: ownership details (7/12 & 8A), area, land type, mutation history."
            ),
        },
        "registration": {
            "name": "IGRG — Gujarat Registration",
            "url": "https://garvi.gujarat.gov.in/",
            "instructions": (
                "Navigate to GARVI portal. Search by document number or party name. "
                "Extract: registered deed details, stamp duty, consideration."
            ),
        },
        "encumbrance": {
            "name": "GARVI — EC",
            "url": "https://garvi.gujarat.gov.in/",
            "instructions": "Search EC on GARVI. Enter property and SRO details.",
        },
        "property_tax": {
            "name": "AMC (Ahmedabad) Property Tax",
            "url": "https://ahmedabadcity.gov.in/",
            "instructions": "Search by property ID or owner name.",
        },
        "rera": "https://gujrera.gujarat.gov.in/",
    },

    "kerala": {
        "state_name": "Kerala",
        "land_records": {
            "name": "E-Rekha — Kerala Land Records",
            "url": "https://erekha.kerala.gov.in/",
            "instructions": (
                "Navigate to E-Rekha. Select district, taluk, village, block, survey number. "
                "Extract: ownership (thandaper), survey details, extent, land sketch."
            ),
        },
        "registration": {
            "name": "PEARL — Kerala Registration",
            "url": "https://pearl.kerala.gov.in/",
            "instructions": (
                "Navigate to PEARL. Use 'EC Search' or 'Document Search'. "
                "Enter SRO, document number or property details. "
                "Extract: deed details, parties, sale consideration."
            ),
        },
        "encumbrance": {
            "name": "PEARL — EC",
            "url": "https://pearl.kerala.gov.in/",
            "instructions": "Search Encumbrance Certificate. Extract all recorded transactions.",
        },
        "property_tax": {
            "name": "Kerala Local Body Tax",
            "url": "https://tax.lsgkerala.gov.in/epayment/",
            "instructions": "Search by building number or owner name.",
        },
        "rera": "https://rera.kerala.gov.in/",
    },

    "madhya_pradesh": {
        "state_name": "Madhya Pradesh",
        "land_records": {
            "name": "MP Bhulekh — Khasra/Khatoni",
            "url": "https://mpbhulekh.gov.in/",
            "instructions": (
                "Navigate to MP Bhulekh. Select district, tehsil, village. "
                "Search by khasra number or owner name. "
                "Extract: ownership details, area, crop info, mutation history."
            ),
        },
        "registration": {
            "name": "SAMPADA — MP Registration",
            "url": "https://www.mpigr.gov.in/",
            "instructions": "Navigate to SAMPADA. Search by document number or party name.",
        },
        "encumbrance": {
            "name": "SAMPADA — EC",
            "url": "https://www.mpigr.gov.in/",
            "instructions": "Search for encumbrance certificate using property details.",
        },
        "property_tax": {
            "name": "Municipal Property Tax",
            "url": "",
            "instructions": "Search relevant municipal corporation portal.",
        },
        "rera": "https://rera.mp.gov.in/",
    },

    "punjab": {
        "state_name": "Punjab",
        "land_records": {
            "name": "PLRS — Punjab Land Records",
            "url": "https://plrs.org.in/",
            "instructions": (
                "Navigate to PLRS. Select district, tehsil, village. "
                "Search by khasra/khewat number or owner name. "
                "Extract: jamabandi, owner names, area, mutations."
            ),
        },
        "registration": {
            "name": "Punjab Registration — PRISM",
            "url": "https://esewa.punjab.gov.in/",
            "instructions": "Navigate to registration search. Enter details and extract deed records.",
        },
        "encumbrance": {
            "name": "PRISM — EC",
            "url": "https://esewa.punjab.gov.in/",
            "instructions": "Search EC with property details.",
        },
        "property_tax": {
            "name": "Municipal Corporation Tax",
            "url": "",
            "instructions": "Search relevant municipal portal.",
        },
        "rera": "https://rera.punjab.gov.in/",
    },

    "haryana": {
        "state_name": "Haryana",
        "land_records": {
            "name": "Jamabandi — Haryana Land Records",
            "url": "https://jamabandi.nic.in/",
            "instructions": (
                "Navigate to Jamabandi Haryana. Select district, tehsil, village. "
                "Search by khewat/khasra number or owner name. "
                "Extract: jamabandi, owner details, area, land use, mutations."
            ),
        },
        "registration": {
            "name": "HARIS — Haryana Registration",
            "url": "https://haris.nic.in/",
            "instructions": "Navigate to HARIS. Search deed records by document number or party name.",
        },
        "encumbrance": {
            "name": "HARIS — EC",
            "url": "https://haris.nic.in/",
            "instructions": "Search for EC using property identifiers.",
        },
        "property_tax": {
            "name": "ULB Property Tax",
            "url": "https://ulbhryndc.org/",
            "instructions": "Search by property ID or owner name.",
        },
        "rera": "https://haryanarera.gov.in/",
    },
}


def get_state_portals(state_key: str) -> dict | None:
    """Get all portal configs for a given state."""
    return STATE_PORTALS.get(state_key)


def get_supported_states() -> list[dict]:
    """Return list of supported states with their keys and display names."""
    return [
        {"key": k, "name": v["state_name"]}
        for k, v in STATE_PORTALS.items()
    ]


def get_all_agents_for_state(state_key: str) -> list[dict]:
    """Build the full list of agent configs for a property verification in a state."""
    state = STATE_PORTALS.get(state_key)
    if not state:
        return []

    agents = []

    # State-level agents
    for portal_type in ["land_records", "registration", "encumbrance", "market_value", "property_tax", "rera"]:
        portal = state.get(portal_type)
        if portal and isinstance(portal, dict) and portal.get("url"):
            agents.append({
                "agent_id": f"{state_key}_{portal_type}",
                "name": portal["name"],
                "url": portal["url"],
                "instructions": portal["instructions"],
                "category": portal_type,
                "level": "state",
            })

    # National agents
    for key, portal in NATIONAL_PORTALS.items():
        agent = {
            "agent_id": f"national_{key}",
            "name": portal["name"],
            "url": portal["url"],
            "instructions": portal["instructions"],
            "category": key,
            "level": "national",
        }
        # RERA URL is state-specific
        if key == "rera":
            rera_url = state.get("rera", "")
            if rera_url:
                agent["url"] = rera_url
            else:
                continue
        agents.append(agent)

    return agents
