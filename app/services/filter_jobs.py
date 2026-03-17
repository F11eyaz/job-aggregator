from __future__ import annotations

from app.core.logging import get_logger
from app.schemas.job import FilteredJob, RawJob

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Developer profile constants
# ---------------------------------------------------------------------------

MY_STACK = [
    "typescript",
    "react",
    "redux",
    "material ui",
    "nestjs",
    "node.js",
    "postgresql",
    "fastapi",
    "django",
    "docker",
    "next.js",
    "javascript",
    "python",
]

POSITIVE_TITLE_KEYWORDS = [
    "frontend",
    "front-end",
    "full-stack",
    "fullstack",
    "full stack",
    "backend",
    "back-end",
    "react",
    "typescript",
    "python",
    "node.js",
    "nodejs",
    "nestjs",
    "fastapi",
    "django",
    "web developer",
    "software engineer",
    "platform engineer",
    "api",
    "integration",
    "intern",
    "internship",
]

NEGATIVE_TITLE_KEYWORDS = [
    "senior",
    "staff",
    "lead",
    "principal",
    "director",
    "manager",
    "3d",
    "webgl",
    "three.js",
    "graphics",
    "android",
    "ios",
    "mobile",
    "devops",
    "qa ",
    "quality assurance",
    "data scientist",
    "machine learning",
    "ml engineer",
    "php developer",
]

NEGATIVE_DESCRIPTION_KEYWORDS = [
    "us only",
    "united states only",
    "must be located in us",
    "must reside in us",
    "us citizens only",
    "eu only",
    "europe only",
    "must be in eu",
    "no remote",
    "on-site only",
    "onsite only",
    "in-office only",
]

# Role relevance keywords used in description scoring
ROLE_RELEVANCE_KEYWORDS = [
    "frontend",
    "backend",
    "full-stack",
    "fullstack",
    "api",
    "rest",
    "graphql",
    "web",
    "saas",
    "platform",
    "integration",
    "intern",
    "internship",
    "software engineer",
    "developer",
]


# ---------------------------------------------------------------------------
# Runtime-mutable threshold (can be updated via API)
# ---------------------------------------------------------------------------

_runtime_score_threshold: int | None = None  # None means use settings


def get_score_threshold() -> int:
    if _runtime_score_threshold is not None:
        return _runtime_score_threshold
    from app.core.config import settings
    return settings.score_threshold


def set_score_threshold(value: int) -> None:
    global _runtime_score_threshold
    _runtime_score_threshold = value


# ---------------------------------------------------------------------------
# Filtering logic
# ---------------------------------------------------------------------------

def _contains_any(text: str, keywords: list[str]) -> bool:
    text_lower = text.lower()
    return any(kw in text_lower for kw in keywords)


def passes_rule_filter(job: RawJob) -> bool:
    """
    Return True if the job passes rule-based pre-filtering.

    Rules (all case-insensitive):
    1. Title must not match negative keywords — UNLESS the job is an internship
       (exception: "senior" is disqualifying even for internships).
    2. Description must not contain negative location/geo keywords.
    3. Title must contain at least one positive keyword.
    """
    title_lower = (job.title or "").lower()
    description_lower = (job.description or "").lower()

    is_internship_title = "intern" in title_lower or "internship" in title_lower

    # Hard negative title check
    for kw in NEGATIVE_TITLE_KEYWORDS:
        if kw in title_lower:
            # Allow internship titles to pass despite most negative keywords,
            # but "senior" always disqualifies
            if kw == "senior":
                # senior intern is unlikely but skip it
                return False
            if is_internship_title:
                continue
            return False

    # Negative description / geo restrictions
    if _contains_any(description_lower, NEGATIVE_DESCRIPTION_KEYWORDS):
        return False

    # Must have at least one positive title keyword
    if not _contains_any(title_lower, POSITIVE_TITLE_KEYWORDS):
        return False

    return True


# ---------------------------------------------------------------------------
# Scoring logic
# ---------------------------------------------------------------------------

def _detect_internship(job: RawJob) -> bool:
    combined = f"{job.title} {job.description or ''}".lower()
    return "intern" in combined or "internship" in combined


def _detect_seniority(job: RawJob) -> str | None:
    """
    Returns one of: 'junior', 'mid', 'senior', 'lead', 'staff', 'entry', or None.
    """
    combined = f"{job.title} {job.description or ''}".lower()
    if any(kw in combined for kw in ("junior", "jr.", "jr ")):
        return "junior"
    if any(kw in combined for kw in ("entry level", "entry-level", "entry ")):
        return "entry"
    if any(kw in combined for kw in ("mid-level", "mid level", " mid ")):
        return "mid"
    if any(kw in combined for kw in ("senior", "sr.", "sr ")):
        return "senior"
    if "staff" in combined:
        return "staff"
    if "lead" in combined:
        return "lead"
    return None


def _detect_remote_in_text(job: RawJob) -> bool:
    combined = f"{job.title} {job.location or ''} {job.description or ''}".lower()
    return "remote" in combined or job.remote_type == "remote"


def _detect_international(job: RawJob) -> bool:
    combined = f"{job.location or ''} {job.description or ''}".lower()
    international_hints = [
        "worldwide",
        "international",
        "anywhere",
        "global",
        "work from anywhere",
    ]
    return any(h in combined for h in international_hints)


def score_job(job: RawJob) -> tuple[int, list[str], str]:
    """
    Calculate match score (0-100), list of matched stack items, and a reason string.
    """
    score = 0
    reason_parts: list[str] = []
    combined = f"{job.title} {job.description or ''}".lower()

    # --- Stack match (up to 40 points) ---
    matched_stack: list[str] = []
    for tech in MY_STACK:
        if tech.lower() in combined:
            matched_stack.append(tech)

    stack_score = 0
    if matched_stack:
        stack_score = min(40, int(40 * len(matched_stack) / len(MY_STACK)))
        score += stack_score
        reason_parts.append(f"stack match: {', '.join(matched_stack)}")

    # --- Level fit (up to +20) ---
    seniority = _detect_seniority(job)
    if seniority in ("junior", "entry"):
        score += 20
        reason_parts.append("junior/entry level")
    elif seniority == "mid":
        score += 20
        reason_parts.append("mid level")
    elif seniority is None:
        score += 10
        reason_parts.append("level not specified")
    elif seniority in ("senior", "staff", "lead"):
        score -= 10
        reason_parts.append(f"seniority penalty ({seniority})")

    # --- Remote / international (up to +20 +10) ---
    if _detect_remote_in_text(job):
        score += 20
        reason_parts.append("remote")
    if _detect_international(job):
        score += 10
        reason_parts.append("international/worldwide")

    # --- Internship bonus (+10) ---
    is_internship = _detect_internship(job)
    if is_internship:
        if seniority not in ("senior", "staff", "lead"):
            score += 10
            reason_parts.append("internship")

    # --- Description relevance (+10) ---
    if _contains_any(combined, ROLE_RELEVANCE_KEYWORDS):
        score += 10
        reason_parts.append("relevant role keywords")

    # Clamp to [0, 100]
    score = max(0, min(100, score))

    reason = "; ".join(reason_parts) if reason_parts else "matched positive keywords"
    return score, matched_stack, reason


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def filter_and_score(job: RawJob) -> FilteredJob | None:
    """
    Apply rule-based filter then scoring.
    Returns FilteredJob if it passes, else None.
    """
    try:
        if not passes_rule_filter(job):
            return None

        score, matched_stack, reason = score_job(job)
        threshold = get_score_threshold()

        if score < threshold:
            logger.debug(
                "Job '%s' at '%s' scored %d (< threshold %d), skipping.",
                job.title,
                job.company,
                score,
                threshold,
            )
            return None

        is_internship = _detect_internship(job)

        return FilteredJob(
            **job.model_dump(),
            match_score=score,
            matched_stack=matched_stack,
            reason=reason,
            is_internship=is_internship,
        )
    except Exception as exc:
        logger.warning(
            "filter_and_score: unexpected error for job '%s' at '%s': %s",
            getattr(job, "title", "?"),
            getattr(job, "company", "?"),
            exc,
        )
        return None
