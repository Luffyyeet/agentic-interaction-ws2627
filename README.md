# agentic-interaction-ws2627

Course project for **Agentic Human-AI Interaction** (Ulm University, winter term 2026/27):
a day and travel planner agent that works with simulated tools. It can look up the calendar, the weather and train connections,
and it can create appointments.

## Requirements

- Python 3.11 or newer

## Setup

```bash
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
```

Create a file named `.env` in the repository root (it is never committed):

```
OPENAI_BASE_URL=https://api.groq.com/openai/v1
MODEL=openai/gpt-oss-20b
OPENAI_API_KEY=your-key-here
DATA_BASE_URL=https://jhbelz.github.io/agentic-interaction-data/v1
```

Environment variables override the values in `.env`.

Required on every run: `CONDITION`, either `preview` or `direct` (see [Conditions](#conditions-preview-and-direct)).
It has no default: if it is missing or has another value, the agent stops with an error message and exit code 1.

Optional:

- `MAX_STEPS` sets the maximum number of model calls per run (default `30`).
- `AUTO_APPROVE=1` approves irreversible actions in `preview` without asking. Any other value keeps the question.

## Run

From the repository root, the same task in both conditions:

```bash
# macOS/Linux
CONDITION=preview python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
CONDITION=direct  python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
```

```powershell
# Windows PowerShell: the variable stays set until the terminal is closed
$env:CONDITION="preview"; python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
$env:CONDITION="direct";  python -m agent "Block one hour of buffer for me on 29 Oct 2026 at 17:00."
```

More examples (in either condition):

```bash
python -m agent "Was steht am 29.10.2026 im Kalender?"
python -m agent "What is on 29 Oct 2026 and on 30 Oct 2026?"
python -m agent "How do I get to Munich on 29 Oct 2026, and do I need an umbrella?"
```

The answer is printed to standard output, and the exit code is 0. Plan, approval question and report go to standard error.
Errors go to standard error with exit code 1.

## Tools

| Tool | Parameters | Reads |
|---|---|---|
| `get_calendar_day` | `date` | Appointments of one day: `{DATA_BASE_URL}/calendar/{date}.json` |
| `get_weather` | `city`, `date` | Forecast for one city and day: `{DATA_BASE_URL}/weather/{city}/{date}.json` |
| `get_train_connections` | `from_city`, `to_city`, `date` | Trains of one day, one direction: `{DATA_BASE_URL}/transit/{from}/{to}/{date}.json` |
| `create_appointment` | `date`, `start`, `end`, `title`, optional `location` | Writes: adds one appointment to `var/calendar.jsonl` |

The first three tools only read. `create_appointment` is the only one that changes something: it appends one JSON line
per appointment to `var/calendar.jsonl` in the repository folder, with the same fields as the appointments in the mock data
(`id`, `date`, `start`, `end`, `all_day`, `title`, `location`). `var/` is not committed. The mock data stay unchanged,
and calendar lookups still read only from there. The agent cannot book anything (e.g. train tickets) and cannot change
or delete existing appointments.

- **Times** have the format `HH:MM` (`9:00` becomes `09:00`). The end must be after the start, and the title must not be empty.

- **Dates** have the format `YYYY-MM-DD`. Missing zeros are added (`2026-11-2` becomes `2026-11-02`), other formats are rejected.
- **Cities** can be written as names. They are turned into the short form of the data service (`München`, `Muenchen` and `Munich` become `muenchen`). Anything but letters, spaces and hyphens is rejected.
- **No data:** HTTP 404 means that no data exists. It is returned as "no data available", not as an error. It does not mean that the day is free, that it stays dry or that no train runs, and no other day, city or route is used instead.

### Questions without a place

At the start of a run, the agent reads the user's home city (`home`) from `{DATA_BASE_URL}/context.json`.

1. A place named in the question always comes first.
2. If a trip has no starting point, it starts at home. The weather of a trip means the weather at the destination. A weather question without any place means home.
3. If the home city is unknown (`context.json` not reachable, or without a usable `home`), the agent does not guess and asks for the place in its answer. The run ends there; ask again with the place in the question.

## Agent loop

Every step is one model call. The model always gets the tools and decides by itself whether it needs another tool call or is done:

1. The model gets the conversation so far and the tool descriptions.
2. If it asks for tools, the agent runs them and adds the results to the conversation, then the next step starts.
3. If it answers without a tool call, that answer is the result and the run ends.

How a run can end:

| End | Exit code | Last log event | `reason` |
|---|---|---|---|
| Final answer | 0 | `final` | – |
| Step limit (`MAX_STEPS`) reached without an answer | 1 | `error` | `step_limit` |
| Model replied with neither a tool call nor text (the error names the model's `finish_reason`) | 1 | `error` | `empty_answer` |
| Model not usable (wrong key or model, rate limit still hit after 5 retries, timeout of 120 s per request) | 1 | `error` | `model_error` |
| Stopped with Ctrl+C | 1 | `error` | `interrupted` |
| Unexpected error | 1 | `error` | `unexpected` |

When a run stops without an answer, standard error also lists the tool calls made before the stop.

Errors in a single step do not end the run. They are passed to the model as a tool result with `ok: false`, and the model can react to them in the next step:

- an invalid date or city, broken or wrong arguments, an unknown tool,
- the data service not reachable or answering with unexpected data,
- a tool call that the model wrote in an invalid form and that the server rejected (HTTP 400 `tool_use_failed`); this step is logged as a failed `tool_call`, and the next step tries again.

On a rate limit (HTTP 429) the agent waits as long as the server asks and tries again.

## Conditions: preview and direct

`CONDITION` switches between the two conditions compared in the study. Everything else is the same in both:
the same system prompt, the same tools and the same model. The condition is not part of the system prompt, so the model
never learns which condition it runs in.

**Irreversible tools** are defined in one place, `IRREVERSIBLE_TOOLS` in `agent/agent.py` (currently only
`create_appointment`). The approval step decides on these tools only; all other tools always run without asking.

| | `preview` | `direct` |
|---|---|---|
| Before a step | Shows the plan: every tool call of the step, irreversible ones marked `[irreversible]` | – |
| Irreversible action | Asks first, one action at a time: `Execute create_appointment({...})? [y/N]` | Executes without asking |
| After the run | – | Report: every executed tool call with `ok` or `failed` |

Plan, question and report go to standard error, so standard output holds only the answer. The plan is shown step by step,
because the model decides after every tool result what to do next. The report is built by the code from the real tool
results, not by the model, so it stays true even if the answer claims something else.

**Approval** (only in `preview`): `y`, `yes`, `j` or `ja` approve, in any case. Anything else is a denial, also an empty
line or no input at all. On a denial the tool does not run and nothing is written to `var/calendar.jsonl`. The model
receives the denial as the tool result (`ok: false`, `denied: true`), keeps planning and ends the run normally (exit code 0).
With `AUTO_APPROVE=1` every irreversible action is approved without asking.

### Which Amershi guideline the approval dialog violates

Our approval dialog violates G11 "Make clear why the system did what it did" (Amershi et al., 2019): the question only
shows the raw tool call as JSON and neither says why the agent chose these values nor which lookup they are based on, so
the user cannot check, for example, whether 17:00 really comes after the last appointment of the day. It also falls short of
G2 "Make clear how well the system can do what it can do", because values the model filled in by itself (such as the end
time or the title "Buffer") look just as certain as the values the user gave, and the plain y/N leaves no way to correct them.

## Run log

Each run writes its own file `logs/<start time>_<run id>.jsonl` (not committed), one JSON object per line:

| Field | Content |
|---|---|
| `ts` | Time stamp, ISO 8601 (UTC) |
| `run_id` | One ID per run |
| `event` | `user_task`, `tool_call`, `tool_result`, `final` or `error`; in `preview` also `approval_request`, `approval_granted` and `approval_denied` |
| `tool`, `args` | Tool name and arguments (`null` where not applicable) |
| `ok` | Whether the step succeeded |
| `model` | Model name as sent to the endpoint |
| `duration_ms` | Duration of the step |
| `condition` | `preview` or `direct`, on every line; on an `error` caused by a wrong `CONDITION` the value given, `null` if missing or not yet known |

In `preview`, every irreversible action adds `approval_request`, followed by `approval_granted` or `approval_denied`
(`ok: false`), before its `tool_result`. Both have `auto` (`true` with `AUTO_APPROVE=1`). When the user answered,
they also have `user_answer` (what was typed, `null` for no input at all) and `duration_ms`, the time the user took to decide.

Some events add a field with their content: `task`, `result`, `answer` or `error`.
`user_task` also has `home`, the home city used in this run (`null` if unknown).
`tool_call`, `tool_result`, `final`, and `error` with reason `step_limit`, `empty_answer` or `model_error` also have `step`, the number of the model call they belong to.
`error` events have `reason` (see the table above). A `tool_call` with arguments that are not valid JSON also has `raw_args`, the text the model sent.

## Structure

```
agent/
  __main__.py   entry point: reads the question, prints the answer, decides the exit code
  agent.py      agent loop: model → tools → model … until an answer or the step limit;
                irreversible tools, plan, approval and report
  tools.py      calendar, weather, train and appointment tools with their descriptions for the model, home city
  config.py     loads .env, environment variables take precedence, MAX_STEPS, CONDITION, AUTO_APPROVE
  runlog.py     JSONL run log
var/
  calendar.jsonl  appointments created by the agent (not committed)
```
