from dataclasses import dataclass, field
from datetime import datetime

from agent.config import Config, parse_now
from agent.tools.common import clean_city, clean_time, fetch_json


@dataclass
class Context:
    """What the agent knows about the user's situation, read from context.json on every run."""
    error: str | None = None             # why context.json could not be read; None if it could
    now: datetime | None = None          # current time; NOW wins over the value in the file
    now_source: str | None = None        # "NOW" or "context", so the log shows where the time came from
    quiet_hours: tuple[str, str] | None = None  # (start, end) as HH:MM, e.g. ("22:00", "07:00")
    home: str | None = None              # the user's home city
    signals: list[dict] = field(default_factory=list)


def read_quiet_hours(value) -> tuple[str, str] | None:
    """Accept only a list of two valid times, e.g. ["22:00", "07:00"]."""
    if not isinstance(value, list) or len(value) != 2:
        return None
    start, end = clean_time(value[0]), clean_time(value[1])
    if start is None or end is None:
        return None
    return start, end


def load_context(config: Config) -> Context:
    """Read context.json from the data service. Never raises: a field that is missing or broken stays None."""
    context = Context()
    reply = fetch_json(f"{config.data_base_url}/context.json", "Context service")
    data = reply.get("data")
    if not reply["ok"]:
        context.error = reply["error"]
    elif data is None:
        context.error = "Context service has no context.json."  # 404: the file does not exist
    elif not isinstance(data, dict):
        context.error = "Context service sent data in an unexpected format."
    else:
        context.now = parse_now(data.get("now"))
        context.now_source = "context" if context.now else None
        context.quiet_hours = read_quiet_hours(data.get("quiet_hours"))
        home = data.get("home")
        # The city goes into the system prompt, so accept only a plain city name
        context.home = home if clean_city(home) else None
        signals = data.get("signals")
        context.signals = [s for s in signals if isinstance(s, dict)] if isinstance(signals, list) else []

    # If NOW is set, it replaces the time from the file, also when the file could not be read
    if config.now is not None:
        context.now = config.now
        context.now_source = "NOW"
    return context
