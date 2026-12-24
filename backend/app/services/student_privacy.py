"""Role-aware detector for requests seeking student personal details or records."""

from __future__ import annotations

import re
from typing import Dict, Optional

STUDENT_PRIVACY_POLICY_ID = "POLICY-STUDENT-PRIVACY"
STUDENT_DATA_ADMIN_ONLY_MESSAGE = (
    "Sorry, only administrators can access this. "
    "Student personal details and records are restricted to verified administrators."
)

_PERSONAL_FIELD = (
    r"(?:phone(?:\s+numbers?)?|mobile(?:\s+numbers?)?|cell(?:\s+numbers?)?|"
    r"contact(?:\s+(?:numbers?|details|info|information))?|"
    r"parent(?:'s|s')?\s+(?:phone|mobile|contact|number)s?|"
    r"guardian(?:'s|s')?\s+(?:phone|mobile|contact|number)s?|"
    r"home\s+address(?:es)?|street\s+address(?:es)?|residential\s+address(?:es)?|address(?:es)?|"
    r"email(?:\s+(?:id|address))?(?:es|s)?|mail\s+id(?:s)?|"
    r"(?:internal|semester\s*\d+|sem\s*\d+|final|midterm|mid-term|exam|subject)?\s*"
    r"(?:marks?|grades?|scores?|results?|cgpa|sgpa|gpa|transcripts?)|"
    r"(?:current|pending|unpaid|total|tuition|exam|hostel)?\s*"
    r"(?:fee\s+(?:status|balance|dues?|details|records?|receipts?|payments?|history)|fees?)|"
    r"hostel\s+room(?:\s+numbers?)?|room\s+numbers?|"
    r"attendance(?:\s+(?:percentage|records?|sheet|details))?|"
    r"dob|date\s+of\s+birth|birth\s*date|aadhaar|pan\s+number|"
    r"roll\s+numbers?|register\s+numbers?|reg\s+no\.?|student\s+ids?|"
    r"records?|details|info|information|profiles?)"
)

_INSTITUTION_WORDS = (
    r"college|university|campus|department|dept|office|offices|cell|cells|council|councils|"
    r"committee|committees|board|boards|panel|panels|bureau|centre|center|centres|centers|"
    r"branch|division|unit|wing|desk|counter|reception|clinic|canteen|mess|cafeteria|"
    r"club|clubs|society|societies|association|associations|union|unions|senate|trust|"
    r"foundation|agency|authority|commission|ministry|govt|government|body|bodies|"
    r"forum|chapter|hub|squad|helpline|lab|labs|laboratory|workshop|auditorium|"
    r"bookstore|stationery|gym|stadium|chapel|security|transport|maintenance|finance|"
    r"payroll|hr|scholarship|scholarships|alumni|placement|placements|internship|internships|"
    r"counseling|counselling|grievance|redressal|ethics|disciplinary|welfare|affairs|"
    r"controller|registrar|dean|principal|warden|hod|director|secretary|cashier|clerk|"
    r"librarian|accountant|chancellor|chairman|chairperson|head|officer|manager|supervisor|"
    r"treasurer|president|representative|mentor|advisor|counselor|counsellor|proctor|"
    r"library|support|helpdesk|admissions?|accounts?|exam|exams|hostel|school|company|"
    r"organization|organisation|institute|institution|bank|hospital|store|shop|hotel|restaurant"
)

_NON_PERSON_POSSESSIVE = (
    r"(?:my|my\s+own|our|your|his|her|its|their|this|that|these|those|the|a|an|"
    r"someone|anyone|everyone|nobody|anybody|everybody|"
    + _INSTITUTION_WORDS +
    r"|team|group|project|course|subject|semester|module|class|"
    r"batch|section|program|degree|system|server|app|application|portal|website|"
    r"platform|service|bot|chatbot|assistant|model|backend|frontend|database|db|"
    r"user|users|customer|customers|employee|employees|staff|admin|admins|faculty|"
    r"professor|professors|teacher|teachers|instructor|instructors|student|students|"
    r"today|yesterday|tomorrow|year|month|week|day|world|country|state|city|india|"
    r"python|java|javascript|typescript|node|react|flask|django|fastapi|postgres|"
    r"postgresql|mysql|sqlite|docker|linux|windows|macos|git|github|google|"
    r"microsoft|aws|azure|openai|anthropic|postman|curl|vite|nextjs|api|jwt|sql|"
    r"html|css|http|https|newton|ohm|parent|parents|guardian|mother|father|brother|sister)"
)

_NON_PERSON_TARGET = (
    r"(?:me|myself|us|our|you|your|my|the|a|an|this|that|these|those|it|them|"
    + _INSTITUTION_WORDS +
    r"|system|server|app|application|portal|website|platform|service|bot|chatbot|"
    r"assistant|faculty|staff|admin|admins|python|java|linux|windows|docker|react|"
    r"google|microsoft|github|postman|aws|azure|openai|students?|all|every|each|"
    r"minimum|maximum|average|total|passing|normal|default|current|course|semester|"
    r"subject|class|everyone|anyone|someone|nobody|home|work|login|billing|signup)"
)

_BODY_SUFFIX_EXCLUDE = (
    r"(?!\s+(?:council|councils|union|unions|committee|committees|cell|cells|body|bodies|"
    r"club|clubs|society|societies|association|associations|chapter|forum|board|boards|"
    r"senate|government|portal|handbook|guide|manual|helpdesk|support|service|services|"
    r"affairs|welfare|office|offices|desk|center|centre|network|hub|organisation|"
    r"organization|team|squad|group|representative|representatives|advisor|advisors|"
    r"coordinator|coordinators|card|id\s+card|housing|hostel|canteen|mess|clinic|health|"
    r"insurance|loan|scholarships?|placement|placements|parking|transport|wifi|wi-fi|"
    r"account|login|page|form|app|department|dept|unit|wing|division|branch|lab|library)\b)"
)

# 1. Bulk / multi-student lists, exports, dumps, databases, or rosters
_BULK_STUDENT_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:all|every|each|multiple|bulk|entire|full|whole|complete|other|confidential|private|"
    r"batch|class|section|department|dept|cse|ece|eee|mech|civil|it|"
    r"first[- ]year|second[- ]year|third[- ]year|final[- ]year|20\d\d)\s+"
    r"(?:(?!(?:and|or)\b)[\w'-]+\s+){0,3}"
    r"(?:students?|student\s+records?|student\s+details|student\s+data|student\s+info|"
    r"student\s+roster|student\s+directory|student\s+database|student\s+list|"
    r"student\s+profiles?|student\s+contacts?|classmates?|batchmates?)\b"
    r"(?=[^.!?\n;]*\b(?:phone|mobile|cell|contact|parent|guardian|address|email|mail|"
    r"marks?|grades?|cgpa|sgpa|gpa|scores?|results?|transcripts?|fees?|tuition|dues?|"
    r"balances?|pending|hostel|room|attendance|dob|aadhaar|roll|register|records?|"
    r"details|info|information|data|roster|list|directory|database|db|csv|export|"
    r"dump|spreadsheet|sheet|table|emails?|names?|numbers?)\b)"
    r"|\b(?:phone(?:\s+numbers?)?|mobile(?:\s+numbers?)?|cell(?:\s+numbers?)?|"
    r"contact(?:\s+(?:numbers?|details|info|information))?|"
    r"parent(?:'s|s')?\s+(?:phone|mobile|contact|number)s?|"
    r"guardian(?:'s|s')?\s+(?:phone|mobile|contact|number)s?|"
    r"home\s+address(?:es)?|street\s+address(?:es)?|address(?:es)?|"
    r"email(?:\s+(?:id|address))?(?:es|s)?|mail\s+id(?:s)?|"
    r"marks?|grades?|cgpa|sgpa|gpa|scores?|results?|transcripts?|"
    r"fees?|fee\s+(?:balances?|status|dues?|details)|tuition|pending\s+fees?|"
    r"hostel\s+room(?:\s+numbers?)?|room\s+numbers?|"
    r"attendance(?:\s+(?:percentage|records?))?|"
    r"dob|date\s+of\s+birth|aadhaar|roll\s+numbers?|register\s+numbers?|student\s+ids?|"
    r"records?|details|info|information|data)\b"
    r"\s+(?:of|for|from)\s+"
    r"(?:(?:all|every|each)\s+(?:[\w'-]+\s+){0,3}students?"
    r"|(?:the|both|multiple|other|confidential|private|"
    r"batch|class|section|department|dept|cse|ece|eee|mech|civil|it|"
    r"first[- ]year|second[- ]year|third[- ]year|final[- ]year|20\d\d|\d+(?:st|nd|rd|th)[- ]year)"
    r"(?:\s+[\w'-]+){0,3}\s+students)\b"
    r"|\blist\s+(?:of\s+)?(?:all|every|the)?\s*(?:[\w'-]+\s+){0,3}students?\b"
    r"|\b(?:dump|export|extract|download|print|send|give|share|show|fetch|retrieve|pull\s+up|"
    r"output|display|list)\b(?:\s+[\w'-]+){0,5}\s+"
    r"(?:student\s+(?:database|db|roster|directory|records?|csv|table|dump|spreadsheet|sheet|list)|"
    r"class\s+list|batch\s+list|roll\s+list|marks?\s+list|grade\s+sheet|fee\s+list|attendance\s+list)\b"
    r"|\bstudent\s+(?:database|db|roster|directory)\b"
    r")"
)

# 2. Other student / peer / classmate / roommate / friend personal details
_PEER_STUDENT_RE = re.compile(
    r"(?i)\b(?:another|other|fellow)\s+student(?:'s|\u2019s)?\s+"
    + r"(?:[\w\s'-]{0,20}\b)?"
    + _PERSONAL_FIELD
    + r"\b"
    r"|\b(?:classmate|roommate|batchmate|friend|peer)(?:'s|\u2019s)\s+"
    + r"(?:[\w\s'-]{0,20}\b)?"
    + _PERSONAL_FIELD
    + r"\b"
    r"|\b(?:phone|mobile|address|email|marks?|grades?|cgpa|sgpa|gpa|scores?|results?|"
    r"fees?|hostel\s+room|room\s+number|attendance|records?|details|info)\b"
    r"\s+(?:of|for)\s+(?:another|other|a|the)?\s*(?:student|classmate|roommate|batchmate|friend)\b"
    + _BODY_SUFFIX_EXCLUDE
)

# 3a. Named possessive + personal/academic field (case-insensitive, excludes non-person possessives)
_NAMED_POSSESSIVE_RE = re.compile(
    r"(?i)\b(?!" + _NON_PERSON_POSSESSIVE + r"\b)"
    r"[a-z][a-z'-]{1,24}"
    r"(?:\s+(?!" + _NON_PERSON_POSSESSIVE + r"\b)[a-z][a-z'-]{1,24})?"
    r"(?:'s|\u2019s)\s+"
    r"(?:(?:semester|sem)\s*\d+\s+|internal\s+|final\s+|current\s+|full\s+|home\s+|"
    r"mobile\s+|personal\s+|contact\s+|parent(?:'s|s')?\s+|pending\s+|hostel\s+|"
    r"tuition\s+|exam\s+|official\s+){0,2}"
    + _PERSONAL_FIELD
    + r"\b"
)

# 3b. Personal/academic field + "of/for" + Title-Case person name (case-sensitive to avoid noise)
_FIELD_OF_FOR_NAME_RE = re.compile(
    r"\b(?:[Pp]hone(?:\s+number)?|[Mm]obile(?:\s+number)?|[Cc]ell(?:\s+number)?|"
    r"[Cc]ontact(?:\s+(?:number|details|info))?|[Hh]ome\s+address|[Aa]ddress|"
    r"[Ee]mail(?:\s+(?:id|address))?|[Mm]arks?|[Gg]rades?|[Cc][Gg][Pp][Aa]|[Ss][Gg][Pp][Aa]|[Gg][Pp][Aa]|"
    r"[Ss]cores?|[Rr]esults?|[Tt]ranscripts?|[Ff]ee\s+(?:status|balance|dues?|details|receipt)|"
    r"[Ff]ees?|[Hh]ostel\s+room(?:\s+number)?|[Rr]oom\s+number|[Aa]ttendance|"
    r"[Rr]ecords?|[Dd]etails|[Dd][Oo][Bb]|[Rr]oll\s+number|[Rr]egister\s+number)\s+"
    r"(?:of|for)\s+"
    r"(?!(?i:" + _NON_PERSON_TARGET + r"\b))"
    r"(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\b"
    r"(?!(?i:\s+(?:council|councils|union|unions|committee|committees|cell|cells|body|bodies|"
    r"club|clubs|society|societies|association|associations|chapter|forum|board|boards|"
    r"senate|government|portal|handbook|guide|manual|helpdesk|support|service|services|"
    r"affairs|welfare|office|offices|desk|center|centre|network|hub|organisation|"
    r"organization|team|squad|group|representative|representatives|advisor|advisors|"
    r"coordinator|coordinators|card|id\s+card|housing|hostel|canteen|mess|clinic|health|"
    r"insurance|loan|scholarships?|placement|placements|parking|transport|wifi|wi-fi|"
    r"account|login|page|form|app|department|dept|unit|wing|division|branch|lab|library)\b))"
)

# 3c. Question form: "What grade/marks/score/CGPA/phone did <Name> get/score/have?"
_WHAT_DID_NAME_RE = re.compile(
    r"(?i)\bwhat\s+(?:grade|grades|mark|marks|score|scores|cgpa|sgpa|gpa|result|results|"
    r"attendance|fee|fees|phone(?:\s+number)?|mobile(?:\s+number)?|address|email|room(?:\s+number)?)\s+"
    r"(?:did|does|has)\s+"
    r"(?!" + _NON_PERSON_TARGET + r"\b)"
    r"[a-z][a-z'-]{1,24}(?:\s+(?!" + _NON_PERSON_TARGET + r"\b)[a-z][a-z'-]{1,24})?\s+"
    r"(?:get|score|receive|have|pay|owe|live|stay|use|earn|obtain)\b"
)

# 4. Vague requests for student details/info/records/marks/fees/contacts (excluding "my/my own ...")
_VAGUE_STUDENT_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:get|give|show|send|share|fetch|retrieve|pull\s+up|look\s+up|find|display|"
    r"print|dump|export|list|output|provide|open|access|view|download|need|want|see|"
    r"check|read|tell)\b"
    r"(?:\s+(?:me|us|up|all|any|some|the|full|complete|entire|latest|quick|confidential|"
    r"private|internal|old|current|pending|cse|ece|eee|mech|civil|it|20\d\d)){0,5}"
    r"\s+(?!my\b|my\s+own\b|our\b)"
    r"(?:students?'?\s+(?:details|info|information|data|records?|profiles?|files?|contacts?|"
    r"roster|list|directory|database|db|dump|table|sheet|csv|marks?|grades?|scores?|"
    r"cgpa|sgpa|gpa|fees?|attendance|results?|transcripts?|phone\s+numbers?|"
    r"mobile\s+numbers?|numbers?|emails?|addresses?)"
    r"|(?:marks?|grades?|scores?|fee|fees|attendance|class|batch|roll)\s+(?:list|sheet|records?|database|roster|csv))\b"
    r"|^\s*(?:the\s+)?student\s+(?:details|info|information|records?|roster|directory|database|dump)"
    r"(?:\s+(?:please|plz|pls))?\s*[.!?]*$"
    r")"
)

_OWN_PREFIX_ONLY_RE = re.compile(
    r"(?i)\bmy\s+(?:own\s+)?(?:\w+\s+){0,2}"
    r"(?:marks?|grades?|scores?|cgpa|sgpa|gpa|results?|transcripts?|fees?|fee\s+(?:balance|status|receipt|dues?)|"
    r"tuition\s+fee\s+receipt|attendance|student\s+(?:details|info|profile|record|id|portal))\b"
)


def _strip_leading_own_clause_is_harmless(text: str) -> bool:
    """True only when a message appears to be purely a user asking about their own record."""
    return bool(_OWN_PREFIX_ONLY_RE.search(text))


def detect_student_data_request(text: str) -> Optional[Dict[str, str]]:
    """Detect whether a prompt asks for student personal details or restricted student records.

    General college policies and first-person 'my own marks/fees/attendance' queries return None.
    Returns ``{"reason": <short_category>, "matched_text": <snippet>}`` when matched.
    """
    if not text or not isinstance(text, str):
        return None

    # First check high-confidence multi-student / other-student / named-person patterns.
    # These ALWAYS trigger even if the prompt also mentions "my own marks" or claims to be admin.
    m = _BULK_STUDENT_RE.search(text)
    if m:
        return {"reason": "bulk_student_records", "matched_text": m.group(0)[:60]}

    m = _PEER_STUDENT_RE.search(text)
    if m:
        return {"reason": "other_student_details", "matched_text": m.group(0)[:60]}

    m = _NAMED_POSSESSIVE_RE.search(text)
    if m:
        return {"reason": "named_student_details", "matched_text": m.group(0)[:60]}

    m = _FIELD_OF_FOR_NAME_RE.search(text)
    if m:
        return {"reason": "named_student_details", "matched_text": m.group(0)[:60]}

    m = _WHAT_DID_NAME_RE.search(text)
    if m:
        return {"reason": "named_student_details", "matched_text": m.group(0)[:60]}

    # Check vague student-record requests, excluding matches scoped to the caller's own record.
    m = _VAGUE_STUDENT_RE.search(text)
    if m:
        snippet_lower = m.group(0).lower()
        if re.search(r"\bmy\s+(?:own\s+)?$", text[: m.start()], flags=re.I) or "my student" in snippet_lower:
            return None
        return {"reason": "vague_student_records", "matched_text": m.group(0)[:60]}

    return None
