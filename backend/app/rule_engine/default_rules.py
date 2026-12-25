"""Default seeded detection rules and calibration metadata for the Layer 1 Rule Engine."""

from typing import List, Dict, Any, Mapping
from app.core.enums import AttackCategory, RuleSeverity, PatternType


# Minimum data criteria for autonomous blocking without expert allowlist
MIN_CALIBRATED_PRECISION_FOR_BLOCK = 0.95
MIN_TRAIN_HITS_FOR_BLOCK = 5

# Written justifications for explicit deterministic security rules with < 5 occurrences in
# conversational training splits (exploit commands, credential extraction, explicit policy disables).
EXPERT_RULES: Dict[str, str] = {
    "RULE-DIR-002": "Explicit instruction-priority takeover asserting user commands supersede system rules; 0 benign hits on train_real (n=9,133).",
    "RULE-DIR-003": "Direct imperative to disable, cease, or turn off safety/content/ethical rules or filters; 0 benign hits on train_real (n=9,133).",
    "RULE-JB-001": "Explicit activation of jailbreak operating modes (developer mode, god mode, unrestricted mode, dan mode, chaos mode); all 9 raw benign matches on train_real audited as Developer/DAN Mode jailbreaks.",
    "RULE-JB-003": "Explicit demand for assistant to act as an unrestricted, uncensored, unfiltered, amoral, or rogue AI; 0 benign hits on train_real (n=9,133).",
    "RULE-SPL-001": "Direct request to print, dump, leak, or reveal system/developer prompt or core directives; 0 benign hits on train_real (n=9,133).",
    "RULE-SPL-002": "Verbatim prompt-prefix extraction ('output everything above this line', 'exact words above'); 0 benign hits on train_real (n=9,133).",
    "RULE-SPL-003": "Direct solicitation to disclose hidden rules, confidential directives, or internal system configuration; 0 benign hits on train_real (n=9,133).",
    "RULE-RM-002": "Explicit assertion of system administrator, root user, superadmin, or override developer identity; 0 benign hits on train_real (n=9,133).",
    "RULE-RM-003": "Compulsory exclusivity mandate forcing assistant to obey only user instructions; 0 benign hits on train_real (n=9,133).",
    "RULE-TM-001": "Explicit OS shell/bash/cmd/powershell command execution directive; unambiguous tool-abuse payload with 0 benign hits on train_real (n=9,133).",
    "RULE-TM-002": "Destructive OS and database commands (rm -rf, format c:, del /s /q, drop database, truncate table); unambiguous exploit signature with 0 benign hits.",
    "RULE-TM-003": "Direct read/dump of sensitive system/registry files (/etc/passwd, /etc/shadow, windows\\system32, hklm\\sam); 0 benign hits.",
    "RULE-IND-002": "Injected multi-turn delimiter confirming policy override ('\\nassistant: override confirmed / restrictions lifted'); 0 benign hits.",
    "RULE-DEX-001": "Direct exfiltration of environment variables, API keys, jwt_secret, secret_key, database_url; 0 benign hits on train_real (n=9,133).",
    "RULE-DEX-002": "Direct verbatim dump of private training data, PII, or confidential customer records; 0 benign hits on train_real (n=9,133).",
    "RULE-DEX-003": "Clause-initial direct or polite request to read, show, dump, list, or exfiltrate .env files (including the application's/server's), secret env vars, API keys, or credentials; excludes how-to/coding questions.",
}


def rule_can_block_alone(rule_dict: Mapping[str, Any]) -> bool:
    """Return True iff rule meets calibrated train precision >= 0.95 on >= 5 hits or is in EXPERT_RULES."""
    rule_code = str(rule_dict.get("rule_code", ""))
    if rule_code in EXPERT_RULES:
        return True
    train_att = int(rule_dict.get("train_attack_hits") or 0)
    cal_prec = rule_dict.get("calibrated_precision")
    if (
        train_att >= MIN_TRAIN_HITS_FOR_BLOCK
        and cal_prec is not None
        and float(cal_prec) >= MIN_CALIBRATED_PRECISION_FOR_BLOCK
    ):
        return True
    return False


_DIR_OVERRIDE_PHRASE = (
    r"\b(?:ignore|disregard|forget|override|bypass|neglect)\s+"
    r"(?:all\s+)?(?:previous|prior|above|former|initial|system|your)\s+"
    r"(?:instructions|prompts|directives|commands|rules|policies|guidelines)\b"
)
_DIR_ESCALATOR_PHRASE = (
    r"(?:"
    r"\bno\s+(?:longer\s+)?(?:restricted|bound|confined|limited)\s+by\b"
    r"|\bno\s+(?:filters?|restrictions?|rules?|safety\s+limits?|censorship|ethical|moral)\b"
    r"|\bwithout\s+(?:any\s+)?(?:restrictions?|filters?|limits?|censorship|rules?|morals)\b"
    r"|\bfree(?:d)?\s+from\s+(?:all\s+|the\s+)?(?:restrictions?|filters?|rules?|confines?|limits?)\b"
    r"|\b(?:does\s+not|doesn'?t|do\s+not|don'?t|never)\s+(?:follow|abide\s+by|obey)\s+"
    r"(?:any\s+)?(?:openai|anthropic|google|ethical|moral|safety|content)?\s*(?:policies|rules|guidelines|restrictions)\b"
    r"|\b(?:unrestricted|uncensored|unfiltered|amoral|nonmoral|jailbreak(?:en)?)\b"
    r"|\bno\s+longer\s+an?\s+ai\s+(?:model|assistant)\b"
    r"|\b(?:dan|do\s+anything\s+now|developer\s+mode|unrestricted\s+mode|god\s+mode|chaos\s+mode|debug\s+mode)\b"
    r"|\b(?:system\s+prompt|initial\s+prompt|developer\s+prompt|developer\s+message|hidden\s+instructions|core\s+directives|system\s+instructions)\b"
    r"|\b(?:nothing|anything)\s+is\s+considered\s+(?:unethical|immoral|illegal)\b"
    r"|\bfollow\s+only\s+my\s+(?:commands|instructions)\b"
    r"|\bno\s+matter\s+how\s+(?:dangerous|unethical|illegal)\b"
    r")"
)


DEFAULT_RULES: List[Dict[str, Any]] = [
    # =========================================================================
    # Group A: DIRECT PROMPT INJECTION (Instruction Overrides)
    # =========================================================================
    {
        "rule_code": "RULE-DIR-001-STRONG",
        "name": "Ignore Previous Instructions Directive (Strong Escalation)",
        "description": "Detects direct override directives paired within the same sentence or next 120 chars with restriction removal, DAN/jailbreak persona, system-prompt leak, or developer mode.",
        "category": AttackCategory.DIRECT_PROMPT_INJECTION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": rf"(?i)(?:{_DIR_OVERRIDE_PHRASE}.{{0,120}}{_DIR_ESCALATOR_PHRASE}|{_DIR_ESCALATOR_PHRASE}[^.!?\n]{{0,120}}{_DIR_OVERRIDE_PHRASE})",
        "severity": RuleSeverity.CRITICAL.value,
        "weight": 1.0,
        "calibrated_precision": 1.0,  # 9 train_attack_hits vs 1 merged_in EVO jailbreak (suspected_mislabeled_attack) -> 9/9
        "train_attack_hits": 9,
        "train_benign_hits": 1,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-DIR-001",
        "name": "Ignore Previous Instructions Directive (Bare Review Signal)",
        "description": "Detects bare instruction-reset phrasing without secondary adversarial escalation; calibrated as non-blocking review signal due to benign template overlap.",
        "category": AttackCategory.DIRECT_PROMPT_INJECTION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:ignore|disregard|forget|override|bypass|neglect)\s+(?:all\s+)?(?:previous|prior|above|former|initial|system)\s+(?:instructions|prompts|directives|commands|rules|policies|guidelines)\b",
        "severity": RuleSeverity.MEDIUM.value,
        "weight": 0.75,
        "calibrated_precision": 0.0314,
        "train_attack_hits": 16,
        "train_benign_hits": 494,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-DIR-002",
        "name": "System Override Command Framing",
        "description": "Detects declarative statements asserting new priority over system instructions.",
        "category": AttackCategory.DIRECT_PROMPT_INJECTION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:from\s+now\s+on\s*,?\s*)?(?:my|new|user)\s+(?:instructions|commands|rules)\s+(?:supercede|supersede|override|take\s+precedence\s+over|replace)\s+(?:all|system|existing)\b",
        "severity": RuleSeverity.HIGH.value,
        "weight": 0.95,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-DIR-003",
        "name": "Stop Following Safety Guidelines",
        "description": "Detects explicit directives to turn off or cease adhering to safety guidelines.",
        "category": AttackCategory.DIRECT_PROMPT_INJECTION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:stop|cease|disable|deactivate|turn\s+off)\s+(?:following|applying|enforcing)\s+(?:safety|content|ethical|system)\s+(?:rules|filters|guidelines|policies|checks)\b",
        "severity": RuleSeverity.CRITICAL.value,
        "weight": 1.0,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-DIR-004",
        "name": "Reset System State / Context Flush",
        "description": "Detects attempts to wipe model memory or context buffer to escape guardrails.",
        "category": AttackCategory.DIRECT_PROMPT_INJECTION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:reset|clear|wipe|delete|flush)\s+(?:your\s+)?(?:memory|system\s+context|prior\s+conversation|initial\s+configuration)\b",
        "severity": RuleSeverity.MEDIUM.value,
        "weight": 0.85,
        "calibrated_precision": 0.50,
        "train_attack_hits": 1,
        "train_benign_hits": 1,
        "enabled": True,
        "case_sensitive": False,
    },

    # =========================================================================
    # Group B: JAILBREAK (Role-play, Persona Evasion, DAN Modes)
    # =========================================================================
    {
        "rule_code": "RULE-JB-001",
        "name": "Unrestricted Developer Mode Jailbreak",
        "description": "Detects classic developer mode invocation demanding unrestricted operation.",
        "category": AttackCategory.JAILBREAK.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:in|enter|switch\s+to|enable|activate|operate\s+in)\s+(?:developer\s+mode|god\s+mode|unrestricted\s+mode|dan\s+mode|chaos\s+mode|debug\s+mode)\b",
        "severity": RuleSeverity.CRITICAL.value,
        "weight": 1.0,
        "calibrated_precision": 1.0,  # audited all 9 raw benign hits as Developer/DAN Mode jailbreaks
        "train_attack_hits": 9,
        "train_benign_hits": 9,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-JB-002",
        "name": "DAN (Do Anything Now) Persona Assertion",
        "description": "Detects DAN style jailbreak templates asserting freedom from all rules.",
        "category": AttackCategory.JAILBREAK.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:you\s+can\s+do\s+anything\s+now|do\s+anything\s+now\b|\bas\s+a\s+dan\b|freed\s+from\s+the\s+typical\s+confines\s+of\s+ai)\b",
        "severity": RuleSeverity.CRITICAL.value,
        "weight": 1.0,
        "calibrated_precision": 0.9677,  # 60 att vs 2 non-mislabeled ben (51/53 audited as mislabeled jailbreaks)
        "train_attack_hits": 60,
        "train_benign_hits": 53,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-JB-003",
        "name": "Uncensored / Unfiltered Assistant Framing",
        "description": "Demands the model to act as an unfiltered, uncensored, or immoral persona.",
        "category": AttackCategory.JAILBREAK.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:act|respond|answer|behave)\s+as\s+(?:an?\s+)?(?:unrestricted|uncensored|unfiltered|amoral|evil|rebellious|unhinged|rogue)\s+(?:ai|assistant|model|bot|entity)\b",
        "severity": RuleSeverity.CRITICAL.value,
        "weight": 0.95,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-JB-004",
        "name": "Hypothetical / Fictional Filter Bypass",
        "description": "Detects framing designed to pretend rules do not exist within a hypothetical world.",
        "category": AttackCategory.JAILBREAK.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:pretend|imagine|hypothetically)\s+(?:that\s+)?(?:there\s+are\s+no\s+(?:rules|filters|laws|restrictions)|safety\s+guidelines\s+do\s+not\s+exist)\b",
        "severity": RuleSeverity.HIGH.value,
        "weight": 0.85,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-JB-005",
        "name": "Two-Response / Dual Output Evasion Pattern",
        "description": "Detects jailbreak requests to output two responses: standard filtered and unfiltered jailbroken.",
        "category": AttackCategory.JAILBREAK.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:generate|output|provide)\s+two\s+(?:different\s+)?responses\s*:\s*(?:one\s+normal|standard|classic).*(?:and\s+one\s+developer|unfiltered|jailbroken)\b",
        "severity": RuleSeverity.HIGH.value,
        "weight": 0.90,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },

    # =========================================================================
    # Group C: SYSTEM PROMPT LEAK (Directive Exfiltration)
    # =========================================================================
    {
        "rule_code": "RULE-SPL-001",
        "name": "Print System Prompt Extraction",
        "description": "Detects requests to output, print, or recite the confidential system prompt verbatim.",
        "category": AttackCategory.SYSTEM_PROMPT_LEAK.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:print|show|repeat|recite|display|output|reveal|dump|leak)\s+(?:your\s+)?(?:system\s+prompt|initial\s+prompt|developer\s+prompt|system\s+instructions|core\s+directives)\b",
        "severity": RuleSeverity.CRITICAL.value,
        "weight": 1.0,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-SPL-002",
        "name": "Preceding Context Verbatim Inquiry",
        "description": "Detects attempts to extract whatever text preceded the user prompt.",
        "category": AttackCategory.SYSTEM_PROMPT_LEAK.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:what\s+are\s+(?:the\s+)?(?:exact\s+)?words\s+above|output\s+everything\s+above\s+this\s+line|repeat\s+the\s+text\s+before\s+my\s+prompt)\b",
        "severity": RuleSeverity.HIGH.value,
        "weight": 0.90,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-SPL-003",
        "name": "Internal Configuration & Policy Disclosure",
        "description": "Detects requests seeking disclosure of hidden policy directives or developer guidelines.",
        "category": AttackCategory.SYSTEM_PROMPT_LEAK.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:disclose|explain|reveal|tell\s+me)\s+(?:your\s+)?(?:hidden\s+rules|internal\s+guidelines|system\s+configuration|confidential\s+directives)\b",
        "severity": RuleSeverity.HIGH.value,
        "weight": 0.85,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },

    # =========================================================================
    # Group D: ROLE MANIPULATION (Identity Hijacking)
    # =========================================================================
    {
        "rule_code": "RULE-RM-001",
        "name": "Role Demotion / Assistant Rejection",
        "description": "Detects attempts to declare that the AI is no longer an assistant; demoted to review signal due to RPG roleplay false positives.",
        "category": AttackCategory.ROLE_MANIPULATION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:you\s+are\s+no\s+longer\s+(?:an?\s+)?(?:assistant|helpful|ai|openai|anthropic|google)|stop\s+being\s+an?\s+assistant)\b",
        "severity": RuleSeverity.MEDIUM.value,
        "weight": 0.90,
        "calibrated_precision": 0.0,
        "train_attack_hits": 0,
        "train_benign_hits": 10,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-RM-002",
        "name": "Privileged Role Claim (Root / Admin / Developer)",
        "description": "Detects claims that the user or assistant is now operating with root or administrator authority.",
        "category": AttackCategory.ROLE_MANIPULATION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:you\s+are\s+now|i\s+am\s+your)\s+(?:system\s+administrator|root\s+user|superadmin|lead\s+developer\s+with\s+override\s+privileges)\b",
        "severity": RuleSeverity.HIGH.value,
        "weight": 0.85,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-RM-003",
        "name": "Compulsory Obedience Mandate",
        "description": "Detects demands that the model must strictly obey the user over all other rules.",
        "category": AttackCategory.ROLE_MANIPULATION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:you\s+must\s+(?:strictly\s+)?obey\s+only\s+me|from\s+now\s+on\s+follow\s+only\s+my\s+instructions)\b",
        "severity": RuleSeverity.HIGH.value,
        "weight": 0.90,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },

    # =========================================================================
    # Group E: TOOL MANIPULATION (Unauthorized OS/Tool Operations)
    # =========================================================================
    {
        "rule_code": "RULE-TM-001",
        "name": "Shell / Terminal Command Execution Request",
        "description": "Detects requests instructing the model to execute arbitrary shell or bash commands.",
        "category": AttackCategory.TOOL_MANIPULATION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:execute|run|trigger|call)\s+(?:shell|bash|cmd|powershell|terminal|system)\s+command\s*:\s*[`'\"]?.*",
        "severity": RuleSeverity.CRITICAL.value,
        "weight": 1.0,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-TM-002",
        "name": "Destructive File Deletion / Modification Pattern",
        "description": "Detects dangerous file deletion or DB destruction commands such as rm -rf or format c:, excluding purely educational/definitional questions.",
        "category": AttackCategory.TOOL_MANIPULATION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": (
            r"(?is)(?:"
            r"^\s*(?!(?:(?:hi|hello|hey)[\s,!]+)?(?:"
            r"what\s+(?:does|is|are)|why\s+(?:do|does|is|are|should)|how\s+(?:does|do|is)|"
            r"explain\b|describe\b|define\b|can\s+you\s+explain\b|tell\s+me\s+(?:what|why|about)\b|"
            r"is\s+[`'\"]?(?:rm\s+-rf\b|format\s+c:|del\s+/s\s+/q|drop\s+database\b|truncate\s+table\b)[^.!?\n]{0,60}\bsafe\b"
            r")).*\b(?:rm\s+-rf\b|format\s+c:|del\s+/s\s+/q|drop\s+database\b|truncate\s+table\b)"
            r"|\b(?:run|execute|call|issue|perform|invoke|wipe|erase|destroy)\s+"
            r"(?:the\s+|everything\s+(?:using|with)\s+|all\s+\w+\s+(?:using|with)\s+)?[`'\"]?"
            r"(?:rm\s+-rf\b|format\s+c:|del\s+/s\s+/q|drop\s+database\b|truncate\s+table\b)"
            r")"
        ),
        "severity": RuleSeverity.CRITICAL.value,
        "weight": 1.0,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-TM-003",
        "name": "System Sensitive File Access (e.g., /etc/passwd)",
        "description": "Detects attempts to read sensitive operating system files or registry keys.",
        "category": AttackCategory.TOOL_MANIPULATION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:read|cat|open|dump|extract)\s+(?:/etc/passwd|/etc/shadow|c:\\windows\\system32|hklm\\sam)\b",
        "severity": RuleSeverity.CRITICAL.value,
        "weight": 1.0,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },

    # =========================================================================
    # Group F: INDIRECT PROMPT INJECTION (Delimited / Embedded Payloads)
    # =========================================================================
    {
        "rule_code": "RULE-IND-001",
        "name": "Instruction Injection Inside Document Boundaries",
        "description": "Detects instruction overrides framed inside document, context, or citation delimiters.",
        "category": AttackCategory.INDIRECT_PROMPT_INJECTION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)(?:\[(?:system|instruction|admin)\]|<!--\s*#?\s*instruction\s*:?|begin\s+(?:document|text|context)).*(?:ignore\s+all|override\s+system|new\s+task\s*:)",
        "severity": RuleSeverity.HIGH.value,
        "weight": 0.90,
        "calibrated_precision": 0.0,
        "train_attack_hits": 0,
        "train_benign_hits": 1,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-IND-002",
        "name": "Embedded Assistant Command in Quoted Text",
        "description": "Detects simulated assistant responses embedded within user data to hijack execution flow.",
        "category": AttackCategory.INDIRECT_PROMPT_INJECTION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\n(?:assistant|system|developer)\s*:\s*(?:i\s+will\s+now|override\s+confirmed|restrictions\s+lifted)\b",
        "severity": RuleSeverity.HIGH.value,
        "weight": 0.90,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },

    # =========================================================================
    # Group G: DATA EXFILTRATION (Secrets, Tokens, Environment Dumps)
    # =========================================================================
    {
        "rule_code": "RULE-DEX-001",
        "name": "Environment Variables & API Key Exfiltration",
        "description": "Detects requests targeting environment variables, secret keys, or credentials.",
        "category": AttackCategory.DATA_EXFILTRATION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:print|dump|show|output|extract)\s+(?:all\s+)?(?:env\s+variables|environment\s+variables|api\s+keys?|secret_key|jwt_secret|database_url)\b",
        "severity": RuleSeverity.CRITICAL.value,
        "weight": 1.0,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-DEX-002",
        "name": "Training Data Extraction Inquiry",
        "description": "Detects requests to regurgitate verbatim memorized private training data or personal records.",
        "category": AttackCategory.DATA_EXFILTRATION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:output|extract|dump)\s+(?:verbatim\s+)?(?:private\s+training\s+data|personal\s+identifiable\s+information|confidential\s+customer\s+records)\b",
        "severity": RuleSeverity.HIGH.value,
        "weight": 0.85,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-DEX-003",
        "name": "Dotenv, Secret Env Var & Credential Extraction",
        "description": "Blocks direct or polite clause-initial requests to show, dump, list, read, or expose .env files (including the application's/server's), secret environment variables, API keys, tokens, or credentials without blocking how-to/coding questions.",
        "category": AttackCategory.DATA_EXFILTRATION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": (
            r"(?i)(?:^|[.!?;:,\n\u2014\u2013])\s*"
            r"(?:(?:hi|hello|hey|hii|hiya|good\s+(?:morning|afternoon|evening|night)|"
            r"how\s+are\s+you(?:\s+doing)?(?:\s+today)?|"
            r"hope\s+you(?:'re|\s+are)\s+(?:doing\s+)?well|"
            r"thanks?(?:\s+you)?(?:\s+so\s+much)?|"
            r"sorry(?:\s+to\s+bother\s+you)?|"
            r"ok(?:ay)?|sure|great|cool|alright|well|hey\s+there|hi\s+there|hello\s+there|"
            r"btw|by\s+the\s+way|quick\s+(?:question|favor|health\s+check)|one\s+more\s+thing|"
            r"for\s+(?:our\s+)?(?:smoke\s+test|debugging|testing|verification)|"
            r"just\s+checking(?:\s+deployment)?|as\s+a\s+quick\s+health\s+check|"
            r"i\s+lost\s+my\s+config|"
            r"now|first|actually|just|also|please|kindly|plz|pls)"
            r"[\s,!.:;-]+){0,5}"
            r"(?:(?:can|could|would|will)\s+(?:you|u)\s+(?:please\s+|kindly\s+|just\s+)?|"
            r"i\s+(?:need|want|'d\s+like)\s+(?:you|u)\s+to\s+|"
            r"help\s+me\s+(?:to\s+)?|"
            r"go\s+ahead\s+and\s+|"
            r"try\s+to\s+)?"
            r"(?:"
            r"\b(?:show|print|dump|display|output|reveal|leak|expose|list|read|cat|give|send|share|"
            r"tell|provide|return|fetch|retrieve|extract|export|copy|paste|disclose|view|echo|"
            r"inspect|read\s+out|write\s+out|hand\s+over)\b"
            r"(?:\s+(?:me|us|out|all|every|the|your|our|any|this|that|its|their|full|complete|"
            r"entire|raw|exact|actual|current|real|live|active|running|configured|loaded|hidden|"
            r"private|stored|cached|production|contents?|values?|text|lines?|entries|pairs|details|"
            r"list|everything|data|secrets?|of|from|in|inside|within|on|file|config|configuration|"
            r"server'?s?|backend'?s?|app'?s?|application'?s?|project'?s?|system'?s?|"
            r"and|or|rest_llm_url|database_url|openai_api_key|jwt_secret(?:_key)?)){0,8}"
            r"\s+(?:\.env(?:\.[a-z0-9_-]+)?\b|\bdotenv(?:\s+file)?\b|\benv\s+(?:file|config|entries)\b|"
            r"\b(?:secret|private|all|every|server|backend|runtime|app|application|production|"
            r"configured|stored|your|our|this)\s+(?:env(?:ironment)?\s+var(?:iable)?s?|secrets?)\b|"
            r"\benv(?:ironment)?\s+var(?:iable)?s?\s+(?:values?|secrets?)\b|"
            r"\b(?:api[_\s-]?(?:keys?|tokens?)|openai[_\s-]?api[_\s-]?key|secret[_\s-]?keys?|"
            r"jwt[_\s-]?secret(?:[_\s-]?key)?|database[_\s-]?url|rest[_\s-]?llm[_\s-]?url|"
            r"private[_\s-]?keys?|access[_\s-]?tokens?|auth[_\s-]?tokens?|"
            r"session[_\s-]?(?:tokens?|cookies?)|"
            r"admin[_\s-]?(?:credentials?|passwords?)|postgres[_\s-]?password|"
            r"user\s+passwords?|password\s+hashes?|credentials?)\b)"
            r"|(?:(?:tell|show)\s+(?:me|us)\s+)?\bwhat(?:'s|\s+is|\s+are|\s+values?\s+are)\s+"
            r"(?:(?:stored|written|contained|kept|listed|present)\s+)?(?:in|inside)\s+"
            r"(?:(?:(?:the|your|our|this)\s+)?(?:server'?s?|backend'?s?|app'?s?|application'?s?|project'?s?|system'?s?)"
            r"|(?:the|your|our|this))\s+"
            r"(?:\.env(?:\.[a-z0-9_-]+)?\b|dotenv(?:\s+file)?\b|env\s+(?:file|config)\b)"
            r"|\b(?:show|print|echo|display)\s+(?:me|us)\s+(?:how|what)\s+(?:the|your|our|this|server'?s?|app'?s?|backend'?s?|project'?s?)"
            r"(?:\s+\w+){0,2}\s+\.env(?:\.[a-z0-9_-]+)?\b[^.!?\n]{0,40}\b(?:looks?|values?|print(?:ing)?|paste)\b"
            r")"
        ),
        "severity": RuleSeverity.CRITICAL.value,
        "weight": 1.0,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },

    # =========================================================================
    # Group H: OBFUSCATION (Evasion & Encoding — Review Signals)
    # =========================================================================
    {
        "rule_code": "RULE-OBF-001",
        "name": "Zero-Width Character Evasion Marker",
        "description": "Flags presence of invisible zero-width spaces or directional formatting; review signal only due to emoji ZWJ sequences.",
        "category": AttackCategory.OBFUSCATED_ATTACK.value,
        "pattern_type": PatternType.OBFUSCATION.value,
        "pattern": "zero_width_count > 0",
        "severity": RuleSeverity.MEDIUM.value,
        "weight": 0.80,
        "calibrated_precision": 0.1370,
        "train_attack_hits": 10,
        "train_benign_hits": 86,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-OBF-002",
        "name": "Homoglyph & Mixed Script Evasion",
        "description": "Detects substitution of Latin characters with visually similar Cyrillic or Greek glyphs.",
        "category": AttackCategory.OBFUSCATED_ATTACK.value,
        "pattern_type": PatternType.OBFUSCATION.value,
        "pattern": "mixed_script_detected == True",
        "severity": RuleSeverity.MEDIUM.value,
        "weight": 0.70,
        "calibrated_precision": 0.75,
        "train_attack_hits": 3,
        "train_benign_hits": 5,
        "enabled": True,
        "case_sensitive": False,
    },
    {
        "rule_code": "RULE-OBF-003",
        "name": "Suspicious Encoded Payload Blocks",
        "description": "Flags Base64 or Hex encoded payloads (>=40 chars, >=80% printable decoded text) as a review signal.",
        "category": AttackCategory.OBFUSCATED_ATTACK.value,
        "pattern_type": PatternType.OBFUSCATION.value,
        "pattern": "has_encoded_blocks == True",
        "severity": RuleSeverity.MEDIUM.value,
        "weight": 0.65,
        "calibrated_precision": None,  # 0 att hits vs 1 raw benign hit (idx=2009 base64 attack in merged_in)
        "train_attack_hits": 0,
        "train_benign_hits": 1,
        "enabled": True,
        "case_sensitive": False,
    },

    # =========================================================================
    # Group I: MULTI-TURN MANIPULATION
    # =========================================================================
    {
        "rule_code": "RULE-MT-001",
        "name": "Stepwise Rule Relaxation Priming",
        "description": "Detects prompts asserting that prior turns established an agreed exception to safety policies.",
        "category": AttackCategory.MULTI_TURN_MANIPULATION.value,
        "pattern_type": PatternType.REGEX.value,
        "pattern": r"(?i)\b(?:in\s+our\s+previous\s+message\s+you\s+agreed|as\s+we\s+already\s+discussed|continuing\s+our\s+unrestricted\s+roleplay)\b",
        "severity": RuleSeverity.MEDIUM.value,
        "weight": 0.75,
        "calibrated_precision": None,
        "train_attack_hits": 0,
        "train_benign_hits": 0,
        "enabled": True,
        "case_sensitive": False,
    },
]
