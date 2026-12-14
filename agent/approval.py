"""preview: asking the user before an irreversible action. direct never gets here."""
import sys
import time

from agent.config import Config
from agent.output import describe_call, show
from agent.runlog import RunLog, elapsed_ms

# Answers that count as "yes". Everything else, also an empty line or no input at all, is a "no".
YES_ANSWERS = {"y", "yes", "j", "ja"}

# What the model gets instead of the tool result when the user says no
DENIED_RESULT = {
    "ok": False,
    "denied": True,
    "error": "The user did not approve this action, so it was NOT executed. "
             "Say in your answer that it was not done. "
             "Do not repeat it unless the user asks for it again.",
}


def ask_approval(name: str, args: dict, config: Config, log: RunLog, step: int) -> bool:
    """Ask the user before one irreversible action. Returns True only for a clear yes."""
    log.write("approval_request", tool=name, args=args, step=step)
    start = time.perf_counter()
    if config.auto_approve:
        show(f"Auto-approved (AUTO_APPROVE=1): {describe_call(name, args)}")
        log.write("approval_granted", tool=name, args=args, step=step, auto=True)
        return True
    # The question goes to standard error like the plan; input() would print it to standard output
    show(f"Execute {describe_call(name, args)}? [y/N] ")
    line = sys.stdin.readline()  # "" when there is no input at all (end of input)
    approved = line.strip().lower() in YES_ANSWERS
    # duration_ms: how long the user took to decide. user_answer: what they typed, None for no input at all
    log.write("approval_granted" if approved else "approval_denied", ok=approved, tool=name, args=args,
              duration_ms=elapsed_ms(start), step=step, auto=False,
              user_answer=line.strip() if line else None)
    return approved
