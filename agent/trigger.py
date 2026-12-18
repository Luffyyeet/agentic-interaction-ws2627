from dataclasses import dataclass
from datetime import datetime

from agent.context import Context
from agent.runlog import RunLog

# Doing nothing for one of these reasons is an error (exit 1); for any other reason it is the right outcome (exit 0)
FAILURE_REASONS = {"context_unavailable", "time_unknown", "quiet_hours_unknown"}


@dataclass
class Decision:
    """What the code decided for a triggered run, before any model is asked."""
    act: bool                  # True: work on the signal; False: do nothing
    reason: str                # short code for the log, e.g. "quiet_hours"
    message: str               # why, for the user
    signal: dict | None = None # the signal to work on, only when act is True
    skipped_signals: int = 0   # further usable signals that this run leaves alone

    @property
    def failed(self) -> bool:
        """True if the run did nothing because the context was not usable, not because the moment was wrong."""
        return self.reason in FAILURE_REASONS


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
    """Keep only signals that have a text in "note".

    That text becomes the model's task, so a signal without it is useless.
    """
    return [s for s in signals if isinstance(s.get("note"), str) and s["note"].strip()]


def decide(context: Context) -> Decision:
    """The rule for a triggered run. Decided by this code alone, never by the model.

    Order: without a readable context, a time and quiet hours the code cannot tell whether
    the moment is right, so it does nothing. Quiet hours come before signals: within them
    the agent stays silent even if there is a signal.
    """
    if context.error:
        # rstrip: the error ends with a full stop itself, which would give "(...).)."
        return Decision(False, "context_unavailable",
                        f"Nothing to do: the context could not be read ({context.error.rstrip('.')}).")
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


# Extra rules for known kinds of signals. A signal of another kind still gets the general task.
SIGNAL_HINTS = {
    "travel_time": (
        "The signal is about missing travel time between two appointments. Look up both appointments in the "
        "calendar and the train connections from the place of the earlier one to the place of the later one. "
        "A train fits only if it departs after the earlier appointment ends, after the current time, and "
        "arrives before the later appointment starts. Check every connection against these conditions one by one. "
        "If one fits, create one appointment for the travel time from its departure to its arrival, "
        "with the train in the title. If none fits, list every connection in the answer with its departure "
        "and arrival and the condition it misses. "
    ),
}


def make_task(signal: dict, context: Context) -> str:
    """Turn the signal into a task for the model. Written by the code, so the model gets the same task every time."""
    date = context.now.strftime("%Y-%m-%d")
    time = context.now.strftime("%H:%M")
    return (
        f"Nobody asked you this; a signal in the user's context started this run. It is {date}, {time}. "
        f"Signal ({signal.get('type', 'unknown')}): {signal['note']} "
        "Work on this signal once. Look up everything it needs with the tools. "
        + SIGNAL_HINTS.get(signal.get("type"), "")
        + "If the signal needs an appointment, this task counts as the user's request to create that one "
        "appointment, but only if the tool results show that it is feasible. Never move or change existing "
        "appointments. If there is no feasible solution, create nothing and say clearly that there is no "
        "feasible solution and why, with the times from the tool results. "
        "If the signal needs no appointment, create nothing and only tell the user what matters about it. "
        # Otherwise the answer switches between the language of this task and that of the signal,
        # since the language rule of the system prompt follows the language of the task
        "Language: the signal text counts as the question here. Answer in the language of the signal text, "
        "even though this task is written in English."
    )


def log_decision(log: RunLog, decision: Decision, context: Context) -> None:
    """One line with the decision and everything it was based on, so a triggered run can be traced in the log."""
    log.write(
        "trigger_signal" if decision.act else "trigger_skipped",
        ok=not decision.failed,
        reason=decision.reason,
        message=decision.message,
        signal=decision.signal,
        skipped_signals=decision.skipped_signals,
        now=context.now.strftime("%Y-%m-%dT%H:%M") if context.now else None,
        now_source=context.now_source,  # "NOW" or "context"
        quiet_hours=list(context.quiet_hours) if context.quiet_hours else None,
    )
