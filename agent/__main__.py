import os
import sys

from agent.agent import AgentStopped, answer
from agent.config import load_config
from agent.context import load_context
from agent.runlog import RunLog
from agent.trigger import decide, log_decision, make_task

USAGE = 'Usage: python -m agent "<your question>"   or   python -m agent --trigger'


def main() -> int:
    # Windows defaults to an old encoding that cannot print every character the model may use
    sys.stdout.reconfigure(encoding="utf-8")
    # Plan, question and report go to standard error and contain city names like "München"
    sys.stderr.reconfigure(encoding="utf-8")

    args = sys.argv[1:]
    # --trigger: no question; the code decides from the context whether there is anything to do
    triggered = bool(args) and args[0] == "--trigger"

    # Created first, so that even a run that fails early leaves a log
    log = RunLog(origin="trigger" if triggered else "user")

    if not args:
        problem = "No question given."
    elif triggered and len(args) > 1:
        problem = "--trigger takes no question."
    elif args[0].startswith("--") and not triggered:
        # Otherwise a mistyped option like --triger would be sent to the model as a question
        problem = f"Unknown option '{args[0]}'."
    else:
        problem = None
    if problem:
        print(f"{problem}\n{USAGE}", file=sys.stderr)
        log.write("error", ok=False, error=problem)
        return 1

    try:
        config = load_config()
    except RuntimeError as error:
        print(error, file=sys.stderr)
        # Log the value as it was given, so a run stopped by a wrong CONDITION shows which one it was
        log.condition = os.environ.get("CONDITION")
        log.write("error", ok=False, error=str(error))
        return 1
    log.model = config.model
    log.condition = config.condition

    try:
        # Read on every run, never cached. If it cannot be read, home stays unknown and the agent asks.
        context = load_context(config)
        if triggered:
            # The rule is code: within quiet hours or without a signal the model is never asked
            decision = decide(context)
            log_decision(log, decision, context)
            if not decision.act:
                # The reason is the result of this run, so it goes to standard output like an answer
                print(decision.message)
                return 1 if decision.failed else 0
            print(decision.message, file=sys.stderr)
            task = make_task(decision.signal, context)
        else:
            task = args[0]
        # From here on both entry points are the same: CONDITION decides whether to ask or execute
        print(answer(task, config, log, context.home))
    except AgentStopped as stop:
        # Ended without an answer: say why and what was done, then exit as an error
        print(stop, file=sys.stderr)
        print(stop.report, file=sys.stderr)
        log.write("error", ok=False, error=str(stop), reason=stop.reason, step=stop.step)
        return 1
    except KeyboardInterrupt:
        # The person stopped the run with Ctrl+C
        print("Stopped by the user.", file=sys.stderr)
        log.write("error", ok=False, error="Stopped by the user.", reason="interrupted")
        return 1
    except Exception as error:
        # Last safety net: whatever else goes wrong, the run still ends visibly in the log
        print(f"Unexpected error: {error}", file=sys.stderr)
        log.write("error", ok=False, error=f"Unexpected error: {error!r}", reason="unexpected")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
