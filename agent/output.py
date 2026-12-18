"""Everything the agent shows besides the result. It all goes to standard error,
so that standard output holds only the answer (or, with --trigger, the reason for doing nothing)."""
import json
import sys

from agent.tools import is_irreversible


def show(text: str) -> None:
    """Print to standard error. Used for plan, question, filter notice, report and errors."""
    print(text, file=sys.stderr, flush=True)


def describe_call(name: str, args: dict) -> str:
    text = f"{name}({json.dumps(args, ensure_ascii=False)})"
    return text + "  [irreversible]" if is_irreversible(name) else text


def describe_done(done: list) -> list[str]:
    """One line per executed tool call with its outcome. Written by the code, not by the model."""
    lines = []
    for name, args, result in done:
        status = "ok" if result["ok"] else f"failed ({result['error']})"
        lines.append(f"  {describe_call(name, args)}: {status}")
    return lines


def make_plan(calls: list, step: int) -> str:
    """preview: what the agent is about to do in this step, shown before anything runs."""
    lines = [f"Plan for step {step}:"]
    for number, (_, name, args, _) in enumerate(calls, start=1):
        lines.append(f"  {number}. {describe_call(name, args)}")
    return "\n".join(lines)


def make_guard_notice(name: str, rules: list[str]) -> str:
    """Both conditions: the safety filter withheld a paragraph of a tool result (see guard.py)."""
    return f"Safety filter: withheld one paragraph of the {name} result (rule: {', '.join(rules)})"


def make_final_report(done: list) -> str:
    """direct: what the agent did, shown after the run. Built from the real tool results,
    so it stays true even if the model's answer claims something else."""
    if not done:
        return "Report: no tool was called."
    return "\n".join(["Report: the agent did the following:"] + describe_done(done))


def make_report(done: list) -> str:
    """List the tool calls of a run that stopped without an answer. Works even when the model does not."""
    if not done:
        return "No tool was called before the stop."
    return "\n".join(["Tool calls before the stop:"] + describe_done(done))
