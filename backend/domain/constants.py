"""Shared domain vocabulary for Aawaz."""

CATEGORIES = (
    {"key": "road_damage", "label": "Road Damage & Potholes", "labelNe": "सडक क्षति र खाल्डो", "departmentKey": "roads"},
    {"key": "waste", "label": "Waste Management", "labelNe": "फोहोरमैला व्यवस्थापन", "departmentKey": "sanitation"},
    {"key": "drainage", "label": "Blocked Drainage & Flooding", "labelNe": "ढल निकास र डुबान", "departmentKey": "drainage"},
    {"key": "road_safety", "label": "Road Safety Hazards", "labelNe": "सडक सुरक्षा जोखिम", "departmentKey": "roads"},
    {"key": "street_lighting", "label": "Street Lighting", "labelNe": "स्ट्रिट लाइट", "departmentKey": "electricity"},
    {"key": "water_supply", "label": "Water Supply", "labelNe": "खानेपानी आपूर्ति", "departmentKey": "drainage"},
    {"key": "public_infrastructure", "label": "Public Infrastructure", "labelNe": "सार्वजनिक पूर्वाधार", "departmentKey": "roads"},
    {"key": "other", "label": "Other Civic Issue", "labelNe": "अन्य नागरिक समस्या", "departmentKey": "general"},
)

CATEGORY_KEYS: tuple[str, ...] = tuple(c["key"] for c in CATEGORIES)
CATEGORY_LABELS: dict[str, str] = {c["key"]: c["label"] for c in CATEGORIES}
CATEGORY_LABELS_NE: dict[str, str] = {c["key"]: c["labelNe"] for c in CATEGORIES}
_CATEGORY_DEPT: dict[str, str] = {c["key"]: c["departmentKey"] for c in CATEGORIES}


def category_to_department_key(category: str) -> str:
    return _CATEGORY_DEPT.get(category, "general")


def is_category_key(value: str) -> bool:
    return value in CATEGORY_LABELS


SEVERITIES: tuple[str, ...] = ("low", "medium", "high", "critical")
SEVERITY_RANK: dict[str, int] = {"low": 1, "medium": 2, "high": 3, "critical": 4}

STATUSES: tuple[str, ...] = ("submitted", "under_review", "in_progress", "resolved", "rejected", "duplicate")
OPEN_STATUSES: tuple[str, ...] = ("submitted", "under_review", "in_progress")

# Municipal workflow transitions. AI can never move a report; only officers/admins can.
STATUS_TRANSITIONS: dict[str, tuple[str, ...]] = {
    "submitted": ("under_review", "in_progress", "resolved", "rejected", "duplicate"),
    "under_review": ("in_progress", "resolved", "rejected", "duplicate"),
    "in_progress": ("resolved", "rejected", "duplicate"),
    "resolved": ("in_progress",),
    "rejected": ("under_review",),
    "duplicate": ("under_review",),
}

DEPARTMENTS = (
    {"key": "roads", "name": "Roads & Infrastructure", "nameNe": "सडक तथा पूर्वाधार"},
    {"key": "sanitation", "name": "Sanitation & Waste Management", "nameNe": "सरसफाइ तथा फोहोरमैला व्यवस्थापन"},
    {"key": "drainage", "name": "Water Supply & Drainage", "nameNe": "खानेपानी तथा ढल व्यवस्थापन"},
    {"key": "electricity", "name": "Street Lighting & Electricity", "nameNe": "बत्ती तथा विद्युत्"},
    {"key": "environment", "name": "Environment & Parks", "nameNe": "वातावरण तथा उद्यान"},
    {"key": "general", "name": "General Administration", "nameNe": "सामान्य प्रशासन"},
)
DEPARTMENT_KEYS: tuple[str, ...] = tuple(d["key"] for d in DEPARTMENTS)

MUNICIPALITY_TYPES: dict[str, str] = {
    "metropolitan": "Metropolitan City",
    "sub_metropolitan": "Sub-Metropolitan City",
    "municipality": "Municipality",
    "rural_municipality": "Rural Municipality",
}

VERIFICATION_ACTIONS: tuple[str, ...] = ("confirm", "resolved", "disputed", "duplicate")

# Local Heroes XP rules — awarded only for validated contributions.
XP_REPORT_VALIDATED = 25
XP_VERIFICATION_VALIDATED = 10
XP_RESOLUTION_CONFIRMED = 10
XP_DAILY_CAP = 80
XP_VERIFICATION_DAILY_LIMIT = 10

XP_REASON_LABELS: dict[str, str] = {
    "report_validated": "Report validated by municipality",
    "verification_validated": "Community verification validated",
    "resolution_confirmed": "Confirmed a resolved issue",
    "report_invalidated": "Report marked as duplicate (XP reversed)",
}
