import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

# .env lives in the repository root, one level above this file's folder
ENV_FILE = Path(__file__).resolve().parent.parent / ".env"

REQUIRED_VARS = ["OPENAI_BASE_URL", "MODEL", "OPENAI_API_KEY", "DATA_BASE_URL"]

# Optional: at most this many model calls per run, so that no run can go on forever
DEFAULT_MAX_STEPS = 30

# The two study conditions: "preview" shows the plan and asks before irreversible actions,
# "direct" executes and reports afterwards. There is no default: the agent must not run without one.
CONDITIONS = ("preview", "direct")

# Format of "now" in context.json and of the optional NOW variable, e.g. 2026-10-29T23:10
NOW_FORMAT = "%Y-%m-%dT%H:%M"


def parse_now(text: str) -> datetime | None:
    """Return the time as a datetime, or None if it is not in the format of NOW_FORMAT."""
    try:
        return datetime.strptime(text, NOW_FORMAT)
    except (ValueError, TypeError):
        return None


@dataclass
class Config:
    base_url: str
    model: str
    api_key: str
    data_base_url: str
    max_steps: int
    condition: str
    auto_approve: bool
    now: datetime | None  # from NOW, replaces "now" from context.json; None if NOW is not set


def load_config() -> Config:
    # override=False: variables already set in the environment win over .env
    load_dotenv(ENV_FILE, override=False)

    missing = [name for name in REQUIRED_VARS if not os.environ.get(name)]
    if missing:
        raise RuntimeError(
            f"Missing configuration: {', '.join(missing)}. "
            f"Set them in {ENV_FILE} or as environment variables."
        )

    max_steps = os.environ.get("MAX_STEPS") or str(DEFAULT_MAX_STEPS)
    if not max_steps.isdigit() or int(max_steps) < 1:
        raise RuntimeError(f"MAX_STEPS must be a whole number of at least 1, not '{max_steps}'.")

    # Checked separately from REQUIRED_VARS, because only two values are allowed
    condition = os.environ.get("CONDITION", "")
    if condition not in CONDITIONS:
        shown = f"'{condition}'" if condition else "missing"
        raise RuntimeError(f"CONDITION must be 'preview' or 'direct' (is {shown}).")

    # Optional. A wrong value stops the run: silently using the time from the context instead
    # would make a test inside quiet hours run outside them without anyone noticing.
    now_text = os.environ.get("NOW", "")
    now = parse_now(now_text) if now_text else None
    if now_text and now is None:
        raise RuntimeError(f"NOW must have the format YYYY-MM-DDTHH:MM, e.g. 2026-10-29T23:10 (is '{now_text}').")

    return Config(
        base_url=os.environ["OPENAI_BASE_URL"],
        model=os.environ["MODEL"],
        api_key=os.environ["OPENAI_API_KEY"],
        data_base_url=os.environ["DATA_BASE_URL"].rstrip("/"),
        max_steps=int(max_steps),
        condition=condition,
        # Only "1" approves without asking; any other value keeps the question
        auto_approve=os.environ.get("AUTO_APPROVE") == "1",
        now=now,
    )
