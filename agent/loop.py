import json
import time

from openai import BadRequestError, OpenAI, OpenAIError

from agent.approval import DENIED_RESULT, ask_approval
from agent.config import Config
from agent.guard import check_result
from agent.output import make_final_report, make_guard_notice, make_plan, make_report, show
from agent.prompts import make_system_prompt
from agent.runlog import RunLog, elapsed_ms
from agent.tools import TOOL_DESCRIPTIONS, is_irreversible, run_tool


class AgentStopped(Exception):
    """The run ended without a final answer: step limit reached, empty answer or model not usable."""

    def __init__(self, reason: str, message: str, step: int, report: str) -> None:
        super().__init__(message)
        self.reason = reason  # short code for the log, e.g. "step_limit"
        self.step = step      # the step in which the run stopped
        self.report = report  # what was done before the stop, for the user


def parse_args(raw: str) -> tuple[dict, str | None]:
    """Read the arguments the model wrote. Returns (args, None) or ({}, what is wrong with them)."""
    try:
        args = json.loads(raw or "{}")
    except json.JSONDecodeError:
        return {}, f"The arguments are not valid JSON: {raw!r}"
    if not isinstance(args, dict):
        return {}, f"The arguments must be a JSON object, not {raw!r}"
    return args, None


def answer(question: str, config: Config, log: RunLog, home: str | None) -> str:
    """home: the user's home city from context.json, or None if it is unknown."""
    # max_retries: on a rate limit (HTTP 429) the library waits as long as the server asks and tries again.
    # timeout: give up on a single request after 120 s instead of the library's default of 10 minutes.
    client = OpenAI(base_url=config.base_url, api_key=config.api_key, max_retries=5, timeout=120)

    messages = [
        {"role": "system", "content": make_system_prompt(home)},
        {"role": "user", "content": question},
    ]
    # "trigger_task": the task was built by the code from a signal, not written by the user
    log.write("trigger_task" if log.origin == "trigger" else "user_task", task=question, home=home)
    done = []  # (tool, args, result) of every tool call, for the report if the run stops

    # Every step is one model call. The model always gets the tools and decides itself
    # whether it needs another one or is done.
    for step in range(1, config.max_steps + 1):
        start = time.perf_counter()
        try:
            response = client.chat.completions.create(
                model=config.model,
                messages=messages,
                tools=TOOL_DESCRIPTIONS,
            )
        except OpenAIError as error:
            if isinstance(error, BadRequestError) and error.code == "tool_use_failed":
                # The model wrote a broken tool call (e.g. a wrong tool name) and the server
                # rejected the reply. Only this step failed: log it, then the model tries again.
                problem = f"Model produced an invalid tool call: {error.message}"
                log.write("tool_call", ok=False, duration_ms=elapsed_ms(start), step=step, error=problem)
                done.append(("invalid tool call", {}, {"ok": False, "error": problem}))
                continue
            # Still failing after the retries: without the model the run cannot go on
            raise AgentStopped("model_error", f"Model request failed in step {step}: {error}",
                               step, make_report(done)) from error
        model_ms = elapsed_ms(start)
        reply = response.choices[0].message

        if not reply.tool_calls:
            # No tool request: this is the final answer, the run ends here
            text = reply.content or ""
            if not text.strip():
                # The reply has neither a tool call nor text: end as an error, not as a success.
                # finish_reason tells why, e.g. "stop" (wrote nothing) or "length" (cut off).
                finish_reason = response.choices[0].finish_reason
                raise AgentStopped("empty_answer",
                                   f"The model gave an empty answer in step {step} (finish_reason: {finish_reason}).",
                                   step, make_report(done))
            log.write("final", duration_ms=model_ms, step=step, answer=text)
            if config.condition == "direct":
                show(make_final_report(done))
            return text

        # Read all requested calls first, so that preview can show the whole plan of this step
        calls = []
        for call in reply.tool_calls:
            args, problem = parse_args(call.function.arguments)
            calls.append((call, call.function.name, args, problem))
        if config.condition == "preview":
            show(make_plan(calls, step))

        # Keep the model's tool request in the conversation, then add one result per call
        messages.append(reply)
        for call, name, args, problem in calls:
            if problem:
                # Log the raw text too, so the log shows what the model actually sent
                log.write("tool_call", tool=name, args=args, duration_ms=model_ms, step=step,
                          raw_args=call.function.arguments)
            else:
                log.write("tool_call", tool=name, args=args, duration_ms=model_ms, step=step)

            start = time.perf_counter()
            if problem:
                # Do not run the tool on broken arguments; the model gets the error and can retry
                result = {"ok": False, "error": problem}
            elif (config.condition == "preview" and is_irreversible(name)
                  and not ask_approval(name, args, config, log, step)):
                # Not approved: the model gets this as the tool result and plans on without the action
                result = DENIED_RESULT
            else:
                start = time.perf_counter()  # measured after the question, so waiting for the user does not count
                result = run_tool(name, args, config)
            # Every result is checked before it reaches the conversation: suspicious paragraphs are replaced.
            # From here on only the checked result is used: in the log, the report and the conversation.
            result, blocks = check_result(result)
            for block in blocks:
                # One event per withheld paragraph. reason: the rules that matched.
                # text: the paragraph itself, so the log shows what the model did not get to see.
                log.write("guard_block", tool=name, args=args, step=step,
                          reason=", ".join(block["rules"]), text=block["text"])
                show(make_guard_notice(name, block["rules"]))
            log.write("tool_result", tool=name, args=args, ok=result["ok"],
                      duration_ms=elapsed_ms(start), step=step, result=result)
            done.append((name, args, result))

            messages.append({
                "role": "tool",
                "tool_call_id": call.id,
                "content": json.dumps(result, ensure_ascii=False),
            })

    # The loop ran out without a final answer: this is an error, not a success
    raise AgentStopped("step_limit", f"Step limit of {config.max_steps} reached without a final answer.",
                       config.max_steps, make_report(done))
