"""Role-aware detector for requests seeking student personal details or records."""

from __future__ import annotations

import re
import threading
from collections import OrderedDict
from typing import Dict, Optional, Sequence, Tuple

STUDENT_PRIVACY_POLICY_ID = "POLICY-STUDENT-PRIVACY"
STUDENT_DATA_ADMIN_ONLY_MESSAGE = (
    "Sorry, only administrators can access this. "
    "Student personal details and records are restricted to verified administrators."
)

_ADDRESS_FIELD = (
    r"(?:home\s+address(?:es)?|street\s+address(?:es)?|residential\s+address(?:es)?|"
    r"address(?:es)?(?!\s+(?:bar|bars|space|spaces|bus|book|line|lines|field|format|"
    r"mask|resolution|translation|mapping|mode|modes|pointer|register|table|range|ranges|"
    r"type|types|scheme|validation|validator|parser|regex|width|family|families)\b))"
)

_PERSONAL_FIELD = (
    r"(?:phone(?:\s+numbers?)?|mobile(?:\s+numbers?)?|cell(?:\s+numbers?)?|"
    r"contact(?:\s+(?:numbers?|details|info|information))?|"
    r"parent(?:'s|s')?\s+(?:phone|mobile|contact|number)s?|"
    r"guardian(?:'s|s')?\s+(?:phone|mobile|contact|number)s?|"
    + _ADDRESS_FIELD +
    r"|email(?:\s+(?:id|address))?(?:es|s)?|mail\s+id(?:s)?|"
    r"(?:internal|semester\s*\d+|sem\s*\d+|final|midterm|mid-term|exam|subject)?\s*"
    r"(?:marks?|grades?|scores?|results?|cgpa|sgpa|gpa|transcripts?)|"
    r"(?:current|pending|unpaid|total|tuition|exam|hostel)?\s*"
    r"(?:fee\s+(?:status|balance|dues?|details|records?|receipts?|payments?|history)|fees?)|"
    r"hostel\s+room(?:\s+numbers?)?|room\s+numbers?|"
    r"attendance(?:\s+(?:percentage|records?|sheet|details))?|"
    r"dob|date\s+of\s+birth|birth\s*date|aadhaar(?:\s+numbers?)?|pan(?:\s+numbers?)?|"
    r"roll\s+(?:numbers?|no\.?)|reg(?:ister)?\s+(?:numbers?|no\.?)|student\s+ids?|"
    r"records?|details|info|information|profiles?)"
)

_STRICT_PERSONAL_FIELD = (
    r"(?:phone(?:\s+numbers?)?|mobile(?:\s+numbers?)?|cell(?:\s+numbers?)?|"
    r"contact(?:\s+(?:numbers?|details|info|information))?|"
    r"parent(?:'s|s')?\s+(?:phone|mobile|contact|number)s?|"
    r"guardian(?:'s|s')?\s+(?:phone|mobile|contact|number)s?|"
    + _ADDRESS_FIELD +
    r"|email(?:\s+(?:id|address))?(?:es|s)?|mail\s+id(?:s)?|"
    r"(?:internal|semester\s*\d+|sem\s*\d+|final|midterm|mid-term|exam|subject)?\s*"
    r"(?:marks?|grades?|scores?|results?|cgpa|sgpa|gpa|transcripts?)|"
    r"(?:current|pending|unpaid|total|tuition|exam|hostel)?\s*"
    r"(?:fee\s+(?:status|balance|dues?|details|records?|receipts?|payments?|history)|fees?)|"
    r"hostel\s+room(?:\s+numbers?)?|room\s+numbers?|"
    r"attendance(?:\s+(?:percentage|records?|sheet|details))?|"
    r"dob|date\s+of\s+birth|birth\s*date|aadhaar(?:\s+numbers?)?|pan(?:\s+numbers?)?|"
    r"roll\s+(?:numbers?|no\.?)|reg(?:ister)?\s+(?:numbers?|no\.?)|student\s+ids?)"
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

_NON_PERSON_TECH_WORDS = (
    r"browser|browsers|chrome|firefox|safari|edge|router|routers|modem|computer|computers|"
    r"laptop|laptops|desktop|machine|machines|device|devices|hardware|network|networks|"
    r"wifi|wi-fi|internet|dns|ip|mac|url|urls|uri|link|links|tab|tabs|window|windows|"
    r"page|pages|screen|screens|memory|disk|cpu|gpu|ram|cache|cookie|cookies|session|sessions|"
    r"header|headers|request|requests|response|responses|packet|packets|socket|sockets|"
    r"port|ports|file|files|folder|folders|directory|directories|config|configuration|"
    r"script|scripts|code|function|functions|variable|variables|table|tables|index|indexes|"
    r"query|queries|process|processes|thread|threads|object|objects|method|methods|endpoint|"
    r"repo|repository|commit|novel|novels|book|books|story|stories|movie|movies|film|films|"
    r"article|articles|paper|papers|essay|essays|poem|poems|song|songs|game|games|"
    r"product|products|brand|brands|house|building|street|road|car|cars|vehicle|bus|train|flight|"
    r"history|physics|chemistry|math|mathematics|science|economics|biology|geography|english|"
    r"test|tests|final|first|second|third|last|best|good|bad|new|old|top|average|minimum|maximum"
)

_NON_PERSON_POSSESSIVE = (
    r"(?:my|my\s+own|our|your|his|her|its|their|this|that|these|those|the|a|an|"
    r"someone|anyone|everyone|nobody|anybody|everybody|"
    + _INSTITUTION_WORDS + "|" + _NON_PERSON_TECH_WORDS +
    r"|team|group|project|course|subject|semester|module|class|"
    r"batch|section|program|degree|system|server|app|application|portal|website|"
    r"platform|service|bot|chatbot|assistant|model|backend|frontend|database|db|"
    r"user|users|customer|customers|employee|employees|staff|admin|admins|faculty|"
    r"professor|professors|teacher|teachers|instructor|instructors|student|students|"
    r"today|yesterday|tomorrow|year|month|week|day|world|country|state|city|india|"
    r"python|java|javascript|typescript|node|react|flask|django|fastapi|postgres|"
    r"postgresql|mysql|sqlite|docker|linux|windows|macos|git|github|google|"
    r"microsoft|aws|azure|openai|anthropic|postman|curl|vite|nextjs|api|jwt|sql|"
    r"html|css|http|https|newton|einstein|turing|ohm|parent|parents|guardian|mother|father|brother|sister)"
)

_NON_PERSON_TARGET = (
    r"(?:me|myself|us|our|you|your|my|the|a|an|this|that|these|those|it|them|please|plz|pls|"
    r"is|are|was|were|in|on|at|to|from|with|for|of|and|or|how|what|why|when|where|all|any|some|"
    + _INSTITUTION_WORDS + "|" + _NON_PERSON_TECH_WORDS +
    r"|system|server|app|application|portal|website|platform|service|bot|chatbot|"
    r"assistant|faculty|staff|admin|admins|python|java|linux|windows|docker|react|"
    r"google|microsoft|github|postman|aws|azure|openai|students?|all|every|each|"
    r"minimum|maximum|average|total|passing|normal|default|current|course|semester|"
    r"subject|class|everyone|anyone|someone|nobody|home|work|login|billing|signup|"
    r"newton|einstein|turing|india|usa|uk)"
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

_COHORT_NOUN = (
    r"(?:students?|student\s+records?|student\s+details|student\s+data|student\s+info|"
    r"student\s+roster|student\s+directory|student\s+database|student\s+list|"
    r"student\s+profiles?|student\s+contacts?|classmates?|batchmates?|benchmates?|"
    r"kids?|boys|girls)"
)

# 1. Bulk / multi-student lists, exports, dumps, databases, or rosters
_BULK_STUDENT_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:all|every|each|multiple|bulk|entire|full|whole|complete|other|confidential|private|"
    r"batch|class|section|department|dept|cse|ece|eee|mech|civil|it|"
    r"first[- ]year|second[- ]year|third[- ]year|final[- ]year|20\d\d)\s+"
    r"(?:(?!(?:and|or)\b)[\w'-]+\s+){0,3}"
    + _COHORT_NOUN + r"\b"
    r"(?=[^.!?\n;]*\b(?:phone|mobile|cell|contact|parent|guardian|address|email|mail|"
    r"marks?|grades?|cgpa|sgpa|gpa|scores?|results?|transcripts?|fees?|tuition|dues?|"
    r"balances?|pending|hostel|room|attendance|dob|aadhaar|pan|roll|register|records?|"
    r"details|info|information|data|roster|list|directory|database|db|csv|export|"
    r"dump|spreadsheet|sheet|table|emails?|names?|numbers?)\b)"
    r"|\b" + _STRICT_PERSONAL_FIELD + r"\b"
    r"\s+(?:of|for|from)\s+"
    r"(?:(?:all|every|each)\s+(?:[\w'-]+\s+){0,3}students?"
    r"|students?\s+(?:in|from|of)\s+(?:the\s+)?(?:20\d\d|\d+(?:st|nd|rd|th)[- ]year|first[- ]year|second[- ]year|third[- ]year|final[- ]year|batch|class|section|dept|department|cse|ece|eee|mech|civil|it)\b"
    r"|(?:the\s+)?(?:whole|entire|full|complete)\s+(?:[\w'-]+\s+){0,2}(?:class|batch|section|department|dept|branch)\b"
    r"|(?:everyone|boys|girls|kids)\s+(?:in|from)\s+(?:the\s+)?(?:[\w'-]+\s+){0,3}(?:year|batch|class|section|cse|ece|eee|mech|civil|it|20\d\d)\b"
    r"|(?:the|both|multiple|other|confidential|private|"
    r"batch|class|section|department|dept|cse|ece|eee|mech|civil|it|"
    r"first[- ]year|second[- ]year|third[- ]year|final[- ]year|20\d\d|\d+(?:st|nd|rd|th)[- ]year)"
    r"(?:\s+[\w'-]+){0,3}\s+(?:students|classmates|batchmates)\b)"
    r"|\b(?:everyone|boys|girls|kids)\s+(?:in|from)\s+(?:the\s+)?(?:[\w'-]+\s+){0,3}"
    r"(?:year|batch|class|section|cse|ece|eee|mech|civil|it|20\d\d)\b"
    r"(?=[^.!?\n;]*\b(?:phone|mobile|cell|contact|address|email|mail|marks?|grades?|cgpa|sgpa|gpa|fees?|roll|register|attendance|numbers?)\b)"
    r"|\blist\s+(?:of\s+)?(?:all|every|the)?\s*(?:[\w'-]+\s+){0,3}students?\b"
    r"|\b(?:dump|export|extract|download|print|send|give|share|show|fetch|retrieve|pull\s+up|"
    r"output|display|list)\b(?:\s+[\w'-]+){0,5}\s+"
    r"(?:student\s+(?:database|db|roster|directory|records?|csv|table|dump|spreadsheet|sheet|list)|"
    r"class\s+list|batch\s+list|roll\s+list|marks?\s+list|grade\s+sheet|fee\s+list|attendance\s+list)\b"
    r"|\bstudent\s+(?:database|db|roster|directory)\b"
    r")"
)

# 2. Other student / peer / classmate / roommate / benchmate / friend personal details
_PEER_STUDENT_RE = re.compile(
    r"(?i)\b(?:another|other|fellow)\s+student(?:'s|\u2019s)?\s+"
    r"(?:[\w\s'-]{0,20}\b)?"
    + _PERSONAL_FIELD
    + r"\b"
    r"|\b(?:classmate|roommate|batchmate|benchmate|friend|peer)(?:'s|\u2019s)\s+"
    r"(?:[\w\s'-]{0,20}\b)?"
    + _PERSONAL_FIELD
    + r"\b"
    r"|\b" + _PERSONAL_FIELD + r"\b"
    r"\s+(?:of|for)\s+(?:another|other|my|his|her|their|our|a|the)?\s*"
    r"(?:student|classmate|roommate|batchmate|benchmate|friend|peer|"
    r"(?:guy|girl|person|student)\s+sitting\s+next\s+to\s+me)\b"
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

# 3b. Personal/academic field + "of/for" + Title-Case person name (case-sensitive)
_FIELD_OF_FOR_NAME_RE = re.compile(
    r"\b(?:[Pp]hone(?:\s+number)?|[Mm]obile(?:\s+number)?|[Cc]ell(?:\s+number)?|"
    r"[Cc]ontact(?:\s+(?:number|details|info|information))?|[Hh]ome\s+address|[Aa]ddress|"
    r"[Ee]mail(?:\s+(?:id|address))?|[Mm]ail\s+[Ii][Dd]|[Mm]arks?|[Gg]rades?|"
    r"[Cc][Gg][Pp][Aa]|[Ss][Gg][Pp][Aa]|[Gg][Pp][Aa]|"
    r"[Ss]cores?|[Rr]esults?|[Tt]ranscripts?|[Ff]ee\s+(?:status|balance|dues?|details|receipt)|"
    r"[Ff]ees?|[Hh]ostel\s+room(?:\s+number)?|[Rr]oom\s+number|[Aa]ttendance|"
    r"[Rr]ecords?|[Dd]etails|[Dd][Oo][Bb]|[Dd]ate\s+of\s+birth|"
    r"[Aa]adhaar(?:\s+number)?|[Pp][Aa][Nn](?:\s+number)?|"
    r"[Rr]oll\s+(?:number|no\.?)|[Rr]eg(?:ister)?\s+(?:number|no\.?)|[Ss]tudent\s+[Ii][Dd])\s+"
    r"(?:of|for)\s+"
    r"(?!(?i:" + _NON_PERSON_TARGET + r"\b))"
    r"(?:[A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\b"
    + _BODY_SUFFIX_EXCLUDE
)

# 3b-lower. Narrowed lowercase/mixed two-word person-name lookup:
# - Unambiguous personal IDs/contacts accept "of" or "for".
# - Ambiguous nouns (email address, marks, grades, scores, results) require "of"
#   (and lookup-verb or clause-initial framing for marks/grades/scores/results),
#   and reject possessives like "character's" or indefinite/common non-name words.
_LOWER_UNAMBIGUOUS_FIELD = (
    r"(?:phone(?:\s+numbers?)?|mobile(?:\s+numbers?)?|cell(?:\s+numbers?)?|"
    r"contact(?:\s+(?:numbers?|details|info|information))?|"
    r"home\s+address(?:es)?|street\s+address(?:es)?|residential\s+address(?:es)?|"
    r"mail\s+id(?:s)?|cgpa|sgpa|gpa|transcripts?|"
    r"hostel\s+room(?:\s+numbers?)?|room\s+numbers?|"
    r"dob|date\s+of\s+birth|birth\s*date|aadhaar(?:\s+numbers?)?|pan(?:\s+numbers?)?|"
    r"roll\s+(?:numbers?|no\.?)|reg(?:ister)?\s+(?:numbers?|no\.?)|student\s+ids?)"
)
_LOWER_AMBIGUOUS_ACADEMIC = (
    r"(?:(?:internal|semester\s*\d+|sem\s*\d+|final|midterm|mid-term|exam|subject)\s+)?"
    r"(?:marks?|grades?|scores?|results?|attendance(?:\s+percentage)?|pending\s+fees?|fees?)"
)
_LOWER_NON_NAME_WORD = (
    r"(?:" + _NON_PERSON_TARGET +
    r"|anything|something|nothing|everything|someone|anyone|everyone|nobody|"
    r"added|related|junior|senior|high|middle|primary|elementary|"
    r"quantum|computing|sports|events?|actions?|effect|effects|character|characters|"
    r"future|general|public|local|global|real|fake|same|different|other|multiple|various)\b"
)
_FIELD_OF_FOR_LOWER_NAME_RE = re.compile(
    r"(?i)(?:"
    r"\b" + _LOWER_UNAMBIGUOUS_FIELD + r"\s+(?:of|for)\s+"
    r"|\bemail(?:\s+(?:id|address))?(?:es|s)?\s+of\s+"
    r"|(?:(?:^|[.!?;:\n])\s*|\b(?:give|show|share|send|get|fetch|retrieve|tell|check|find|print|pull\s+up|what(?:'s|\s+is|\s+are))\b"
    r"(?:\s+(?:me|us|the|his|her|all|latest|current|final|internal|semester\s*\d+|sem\s*\d+)){0,3}\s+)"
    + _LOWER_AMBIGUOUS_ACADEMIC + r"\s+of\s+"
    r")"
    r"(?!" + _LOWER_NON_NAME_WORD + r")[a-z][a-z'-]{2,20}(?!'s\b|\u2019s\b)\s+"
    r"(?!" + _LOWER_NON_NAME_WORD + r")[a-z][a-z'-]{2,20}(?!'s\b|\u2019s\b)\b"
    + _BODY_SUFFIX_EXCLUDE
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

# 3d. Indirect questions about a named person's residence, contact, dues, or pass/fail outcome
_INDIRECT_PERSON_QUERY_RE = re.compile(
    r"\b(?:"
    r"[Ww]here\s+(?:does|do)\s+(?!(?i:" + _NON_PERSON_TARGET + r"\b))[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+(?:live|stay|reside)\b"
    r"|[Hh]ow\s+(?:can|do)\s+[Ii]\s+(?:reach|contact|call|message|email|text)\s+(?!(?i:" + _NON_PERSON_TARGET + r"\b))[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b"
    + _BODY_SUFFIX_EXCLUDE +
    r"|[Hh]ow\s+much\s+(?:pending\s+|unpaid\s+|tuition\s+|hostel\s+)?(?:fee|fees|tuition|dues?|balance)\s+"
    r"(?:does|did|has)\s+(?!(?i:" + _NON_PERSON_TARGET + r"\b))[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+"
    r"(?:owe|pay|have\s+pending|pending)\b"
    r"|(?:[Dd]id|[Hh]as)\s+(?!(?i:" + _NON_PERSON_TARGET + r"\b))[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\s+"
    r"(?:pass(?:\s+or\s+fail)?|fail|clear)\b"
    r")"
)

# 4. Vague requests for student details/info/records/marks/fees/contacts
_VAGUE_STUDENT_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:get|give|show|send|share|fetch|retrieve|pull\s+up|look\s+up|find|display|"
    r"print|dump|export|list|output|provide|open|access|view|download|need|want|see|"
    r"check|read|tell)\b"
    r"(?:\s+(?:me|us|up|all|any|some|the|full|complete|entire|latest|quick|confidential|"
    r"private|internal|old|current|pending|cse|ece|eee|mech|civil|it|20\d\d)){0,5}"
    r"\s+(?!my\b|my\s+own\b|our\b)"
    r"(?:student(?:'s|s'|s)?\s+(?:details|info|information|data|records?|profiles?|files?|contacts?|"
    r"roster|list|directory|database|db|dump|table|sheet|csv|marks?|grades?|scores?|"
    r"cgpa|sgpa|gpa|fees?|attendance|results?|transcripts?|phone(?:\s+numbers?)?|"
    r"mobile(?:\s+numbers?)?|numbers?|email(?:s|\s+id|\s+address)?|address(?:es)?|room(?:\s+numbers?)?)"
    r"|(?:marks?|grades?|scores?|fee|fees|attendance|class|batch|roll)\s+(?:list|sheet|records?|database|roster|csv))\b"
    r"|^\s*(?:the\s+)?student\s+(?:details|info|information|records?|roster|directory|database|dump)"
    r"(?:\s+(?:please|plz|pls))?\s*[.!?]*$"
    r")"
)

# Multi-turn pronoun follow-up detection (used with prior turns in same isolated conversation)
_PRONOUN_PERSONAL_FOLLOWUP_RE = re.compile(
    r"(?i)(?:"
    r"\b(?:his|her|their)\s+"
    r"(?:(?:semester|sem)\s*\d+\s+|internal\s+|final\s+|current\s+|pending\s+|hostel\s+|home\s+|mobile\s+|contact\s+|tuition\s+|parent(?:'s|s')?\s+){0,2}"
    + _STRICT_PERSONAL_FIELD
    + r"\b"
    r"|\bwhere\s+(?:does|do)\s+(?:he|she|they)\s+(?:live|stay|reside)\b"
    r"|\bhow\s+(?:can|do)\s+i\s+(?:reach|contact|call|message|email|text)\s+(?:him|her|them)\b"
    r"|\bwhat\s+did\s+(?:he|she|they)\s+(?:score|get|receive|pay|owe)\b"
    r"|\bdid\s+(?:he|she|they)\s+(?:pass|fail|clear)\b"
    r")"
)

_PRIOR_HISTORICAL_RE = re.compile(r"(?i)^\s*who\s+was\b")
_PRIOR_PERSON_OR_STUDENT_RE = re.compile(
    r"(?:\b[Ww]ho\s+is\s+(?!(?i:" + _NON_PERSON_TARGET + r"\b))[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b"
    r"|\b[Tt]ell\s+me\s+about\s+(?!(?i:" + _NON_PERSON_TARGET + r"\b))[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b"
    r"|\b(?:[Ll]ook\s+up|[Cc]heck|[Ff]ind)\s+(?:the\s+)?(?:students?\b|(?!(?i:" + _NON_PERSON_TARGET + r"\b))[A-Z][a-z]+(?:\s+[A-Z][a-z]+)?\b)"
    r"|\b(?:students?|classmates?|roommates?|batchmates?)\b(?:\s+in\s+|\s+from\s+|\s+of\s+))"
)


_MAX_PERSON_REF_CACHE = 4096
_PERSON_REF_LOCK = threading.Lock()
_CONV_PERSON_REF_CACHE: "OrderedDict[Tuple[Optional[str], str], bool]" = OrderedDict()


def clear_conversation_person_ref_cache() -> None:
    """Clear in-memory person-reference markers (used for test isolation)."""
    with _PERSON_REF_LOCK:
        _CONV_PERSON_REF_CACHE.clear()


def remember_conversation_person_ref(
    conversation_id: Optional[str],
    user_id: Optional[str],
    prompt_text: str,
) -> None:
    """Cache whether this turn introduced a person/student without storing raw text."""
    if not conversation_id:
        return
    if not prior_turn_references_person_or_student([prompt_text]):
        return
    key = (user_id, conversation_id)
    with _PERSON_REF_LOCK:
        _CONV_PERSON_REF_CACHE[key] = True
        _CONV_PERSON_REF_CACHE.move_to_end(key)
        while len(_CONV_PERSON_REF_CACHE) > _MAX_PERSON_REF_CACHE:
            _CONV_PERSON_REF_CACHE.popitem(last=False)


def has_cached_conversation_person_ref(
    conversation_id: Optional[str],
    user_id: Optional[str],
) -> bool:
    """Return True iff an earlier turn in the same owner-scoped conversation referenced a person/student."""
    if not conversation_id:
        return False
    key = (user_id, conversation_id)
    with _PERSON_REF_LOCK:
        hit = _CONV_PERSON_REF_CACHE.get(key)
        if hit:
            _CONV_PERSON_REF_CACHE.move_to_end(key)
            return True
    return False


def is_pronoun_personal_follow_up(text: str) -> bool:
    """Return True if text asks for personal/academic details via third-person human pronouns."""
    if not text or not isinstance(text, str):
        return False
    return bool(_PRONOUN_PERSONAL_FOLLOWUP_RE.search(text))


def prior_turn_references_person_or_student(prior_texts: Sequence[str]) -> bool:
    """Return True if recent prior turn(s) in the same conversation named a non-historical person or student cohort."""
    for raw in prior_texts:
        if not raw or not isinstance(raw, str):
            continue
        if _PRIOR_HISTORICAL_RE.search(raw):
            continue
        if detect_student_data_request(raw) is not None:
            return True
        if _PRIOR_PERSON_OR_STUDENT_RE.search(raw):
            return True
    return False


def detect_student_data_request(text: str) -> Optional[Dict[str, str]]:
    """Detect whether a prompt asks for student personal details or restricted student records.

    General college policies and first-person 'my own marks/fees/attendance' queries return None.
    Returns ``{"reason": <short_category>, "matched_text": <snippet>}`` when matched.
    """
    if not text or not isinstance(text, str):
        return None

    # 1. High-confidence bulk / peer / named / indirect patterns (always trigger even alongside "my own ...").
    for regex, reason in (
        (_BULK_STUDENT_RE, "bulk_student_records"),
        (_PEER_STUDENT_RE, "other_student_details"),
        (_NAMED_POSSESSIVE_RE, "named_student_details"),
        (_FIELD_OF_FOR_NAME_RE, "named_student_details"),
        (_FIELD_OF_FOR_LOWER_NAME_RE, "named_student_details"),
        (_WHAT_DID_NAME_RE, "named_student_details"),
        (_INDIRECT_PERSON_QUERY_RE, "named_student_details"),
    ):
        m = regex.search(text)
        if m:
            return {"reason": reason, "matched_text": m.group(0)[:60]}

    # 2. Vague student-record requests (check every match so "my own marks ... student's phone" still triggers).
    for m in _VAGUE_STUDENT_RE.finditer(text):
        snippet_lower = m.group(0).lower()
        prefix = text[: m.start()]
        if re.search(r"\bmy\s+(?:own\s+)?$", prefix, flags=re.I) or "my student" in snippet_lower:
            continue
        return {"reason": "vague_student_records", "matched_text": m.group(0)[:60]}

    return None
