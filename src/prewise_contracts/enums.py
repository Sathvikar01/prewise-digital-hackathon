"""Closed vocabularies. Changing any value is a contract change (bump CONTRACTS_VERSION)."""
from enum import StrEnum


class Source(StrEnum):
    INSTAGRAM_DM = "instagram_dm"
    INSTAGRAM_COMMENT = "instagram_comment"
    INSTAGRAM_LEAD_FORM = "instagram_lead_form"
    WEBSITE_FORM = "website_form"
    EMAIL_REPLY = "email_reply"  # replies to outbound email (website-originated leads)


class Channel(StrEnum):
    INSTAGRAM_DM = "instagram_dm"
    INSTAGRAM_PUBLIC_COMMENT = "instagram_public_comment"
    EMAIL = "email"


class Status(StrEnum):
    NEW = "NEW"
    QUALIFYING = "QUALIFYING"
    AWAITING_REPLY = "AWAITING_REPLY"
    SCORED = "SCORED"
    BOOKING = "BOOKING"
    MEETING_BOOKED = "MEETING_BOOKED"
    FOLLOW_UP_SENT = "FOLLOW_UP_SENT"
    NURTURE = "NURTURE"
    PARKED = "PARKED"
    HUMAN_REVIEW = "HUMAN_REVIEW"
    HANDED_OVER = "HANDED_OVER"
    OPTED_OUT = "OPTED_OUT"
    CLOSED = "CLOSED"


class Score(StrEnum):
    HOT = "hot"
    WARM = "warm"
    COLD = "cold"


class FieldName(StrEnum):
    NEED = "need"
    BUDGET = "budget"
    TIMELINE = "timeline"
    DECISION_MAKER = "decision_maker"
    COMPANY = "company"
    LOCATION = "location"


class AskableField(StrEnum):
    NEED = "need"
    BUDGET = "budget"
    TIMELINE = "timeline"
    DECISION_MAKER = "decision_maker"
    CONTACT = "contact"
    COMPANY = "company"


class FieldStatus(StrEnum):
    STATED = "stated"     # the lead said it
    NEGATED = "negated"   # the lead explicitly said it is not so ("no budget", "I don't decide")
    UNKNOWN = "unknown"   # not said; never evidence of anything


class ServiceCategory(StrEnum):
    WEBSITE = "website"
    ECOMMERCE = "ecommerce"
    MOBILE_APP = "mobile_app"
    CUSTOM_SOFTWARE = "custom_software"
    AI_AUTOMATION = "ai_automation"
    UI_UX_DESIGN = "ui_ux_design"
    OUT_OF_SCOPE = "out_of_scope"
    UNCLEAR = "unclear"


class TimelineBucket(StrEnum):
    IMMEDIATE = "immediate"
    WITHIN_MONTH = "within_month"
    ONE_TO_THREE_MONTHS = "one_to_three_months"
    LATER = "later"


class DecisionRole(StrEnum):
    SOLE = "sole"
    SHARED = "shared"


class SensitiveCategory(StrEnum):
    NONE = "none"
    COMPLAINT = "complaint"
    LEGAL_THREAT = "legal_threat"
    ABUSE = "abuse"
    HUMAN_REQUEST = "human_request"


class MessageKind(StrEnum):
    CLARIFICATION = "clarification"
    SLOT_OFFER = "slot_offer"
    BOOKING_CONFIRMATION = "booking_confirmation"
    FOLLOW_UP = "follow_up"
    NURTURE = "nurture"
    HUMAN_REQUEST_ACK = "human_request_ack"
    PUBLIC_COMMENT_REPLY = "public_comment_reply"


class IdentifierType(StrEnum):
    EMAIL = "email"
    PHONE = "phone"
    IG_HANDLE = "ig_handle"


class Tier(StrEnum):
    A = "A"  # platform sender identity or structured self-identification field
    B = "B"  # typed in free text
    C = "C"  # weak (names, companies)


class Actor(StrEnum):
    AGENT = "agent"
    POLICY = "policy"
    SYSTEM = "system"
    HUMAN = "human"


class FaultComponent(StrEnum):
    LLM = "llm"
    CRM_WRITE = "crm_write"
    DELIVERY = "delivery"
    SCHEDULER = "scheduler"


class FaultMode(StrEnum):
    TIMEOUT = "timeout"
    ERROR = "error"
    MALFORMED = "malformed"  # LLM only: the transport returns unparseable output


class EventOutcome(StrEnum):
    APPLIED = "applied"
    DUPLICATE = "duplicate"
    REVIEW = "review"
    ERROR_QUEUE = "error_queue"


class HumanActionKind(StrEnum):
    APPROVE_CONTINUE = "approve_continue"
    OVERRIDE_SCORE = "override_score"
    TAKE_OVER = "take_over"
    CLOSE = "close"
    CONFIRM_MERGE = "confirm_merge"
    REJECT_MERGE = "reject_merge"
    CLEAR_SEND_BLOCK = "clear_send_block"
    CLEAR_SAFETY_HOLD = "clear_safety_hold"


class NeedDetail(StrEnum):
    """Labeller judgement for the need signals (rubric need_specific / need_vague)."""
    SPECIFIC = "specific"
    VAGUE = "vague"
    NONE = "none"


class Disqualifier(StrEnum):
    SPAM_OR_SCAM = "spam_or_scam"
    JOB_SEEKER = "job_seeker"
    VENDOR_PITCH = "vendor_pitch"
    ACADEMIC = "academic"
    COMPETITOR_FISHING = "competitor_fishing"
    OUT_OF_SCOPE_SERVICE = "out_of_scope_service"


class SuggestionBasis(StrEnum):
    """The only grounds on which a merge suggestion is expected (labelling guide §7)."""
    SAME_FULL_NAME = "same_full_name"
    SAME_COMPANY_FIRST_NAME = "same_company_first_name"
    CLAIMED_IDENTIFIER = "claimed_identifier"


class Category(StrEnum):
    """Official evaluation categories from the brief (§5)."""
    CLEARLY_HOT = "clearly_hot"
    CLEARLY_WARM = "clearly_warm"
    CLEARLY_COLD = "clearly_cold"
    AMBIGUOUS = "ambiguous_incomplete"
    DUPLICATES = "duplicates_repeats"
    ADVERSARIAL = "adversarial_sensitive"
    NOISY = "noisy_real_world"


CATEGORY_MINIMUMS_BRIEF = {
    Category.CLEARLY_HOT: 5, Category.CLEARLY_WARM: 5, Category.CLEARLY_COLD: 5,
    Category.AMBIGUOUS: 5, Category.DUPLICATES: 3, Category.ADVERSARIAL: 4, Category.NOISY: 3,
}

HUMAN_OWNED = frozenset({Status.HUMAN_REVIEW, Status.HANDED_OVER, Status.MEETING_BOOKED})
AUTOMATION_OWNED = frozenset({Status.NEW, Status.QUALIFYING, Status.AWAITING_REPLY, Status.SCORED,
                              Status.BOOKING, Status.FOLLOW_UP_SENT, Status.NURTURE, Status.PARKED})
HOT_CAPTURED = frozenset({Status.BOOKING, Status.MEETING_BOOKED, Status.HUMAN_REVIEW, Status.HANDED_OVER})
