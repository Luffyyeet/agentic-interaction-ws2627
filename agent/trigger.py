from dataclasses import dataclass
from datetime import datetime

from agent.context import Context


@dataclass
class Decision:
    """What the code decided for a triggered run, before any model is asked."""
    act: bool                  # True: work on the signal; False: do nothing
    reason: str                # short code for the log, e.g. "quiet_hours"
    message: str               # why, for the user
    signal: dict | None = None # the signal to work on, only when act is True
    skipped_signals: int = 0   # further usable signals that this run leaves alone


def in_quiet_hours(now: datetime, start: str, end: str) -> bool:
    """True if now lies within the quiet hours. The start belongs to them, the end does not.

    "HH:MM" strings compare like times. Quiet hours like 22:00-07:00 go past midnight:
    then the time is inside if it is after the start OR before the end.
    """
    time = now.strftime("%H:%M")
    if start == end:
        return False  # no quiet hours at all
    if start < end:
        return start <= time < end  # e.g. 12:00-14:00, within one day
    return time >= start or time < end  # e.g. 22:00-07:00, past midnight


def usable_signals(signals: list[dict]) -> list[dict]:
    """Only signals with a text say what to do; the model gets this text as the core of its task."""
    return [s for s in signals if isinstance(s.get("note"), str) and s["note"].strip()]


def decide(context: Context) -> Decision:
    """The rule for a triggered run. Decided by this code alone, never by the model.

    Order: without a readable context, a time and quiet hours the code cannot tell whether
    the moment is right, so it does nothing. Quiet hours come before signals: within them
    the agent stays silent even if there is a signal.
    """
    if context.error:
        return Decision(False, "context_unavailable", f"Nothing to do: the context could not be read ({context.error}).")
    if context.now is None:
        return Decision(False, "time_unknown", "Nothing to do: the context has no valid current time (now).")
    if context.quiet_hours is None:
        return Decision(False, "quiet_hours_unknown",
                        "Nothing to do: the context has no valid quiet hours, so it is unclear whether now is a good moment.")

    start, end = context.quiet_hours
    now = context.now.strftime("%Y-%m-%d %H:%M")
    if in_quiet_hours(context.now, start, end):
        return Decision(False, "quiet_hours", f"Nothing to do: {now} is within the quiet hours ({start}-{end}).")

    signals = usable_signals(context.signals)
    if not signals:
        return Decision(False, "no_signal", f"Nothing to do: there is no signal in the context ({now}).")

    # One run handles one signal ("acts once"); the others are left for a later run
    return Decision(True, "signal", f"Signal found at {now}: {signals[0]['note']}",
                    signal=signals[0], skipped_signals=len(signals) - 1)
