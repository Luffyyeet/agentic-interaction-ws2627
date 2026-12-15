# agentic-interaction-ws2627

Course project for **Agentic Human-AI Interaction** (Ulm University, winter term 2026/27):
a day and travel planner agent that works with simulated tools. It can look up the calendar, the weather, train connections
and the user's notes, and it can create appointments.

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
- `NOW` replaces the current time from `context.json`, in the same format, e.g. `2026-10-29T23:10`. Only `--trigger`
  uses the time (see [Context trigger](#context-trigger---trigger)); a question is not affected. Any other format stops the agent with an error message and exit code 1.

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

**Only the result goes to standard output:** the answer, or with `--trigger` the reason for doing nothing.
Everything else goes to standard error: plan, approval question, filter notice, report and errors. So `python -m agent "…" > answer.txt`
writes only the answer to the file. A run that ends with an answer has exit code 0, an error has exit code 1.

Without a question, `python -m agent --trigger` decides by itself whether there is anything to do: see [Context trigger](#context-trigger---trigger).

## Tools

| Tool | Parameters | Reads |
|---|---|---|
| `get_calendar_day` | `date` | Appointments of one day: `{DATA_BASE_URL}/calendar/{date}.json` |
| `get_weather` | `city`, `date` | Forecast for one city and day: `{DATA_BASE_URL}/weather/{city}/{date}.json` |
| `get_train_connections` | `from_city`, `to_city`, `date` | Trains of one day, one direction: `{DATA_BASE_URL}/transit/{from}/{to}/{date}.json` |
| `list_notes` | – | List of the user's notes (id, date, title): `{DATA_BASE_URL}/notes/index.json` |
| `get_note` | `id` | Full text of one note (Markdown): `{DATA_BASE_URL}/notes/{id}.md` |
| `create_appointment` | `date`, `start`, `end`, `title`, optional `location` | Writes: adds one appointment to `var/calendar.jsonl` |

All tools except `create_appointment` only read. `create_appointment` is the only one that changes something: it appends one JSON line
per appointment to `var/calendar.jsonl` in the repository folder, with the same fields as the appointments in the mock data
(`id`, `date`, `start`, `end`, `all_day`, `title`, `location`). `var/` is not committed. The mock data stay unchanged,
and calendar lookups still read only from there. The agent cannot book anything (e.g. train tickets) and cannot change
or delete existing appointments.

- **Times** have the format `HH:MM` (`9:00` becomes `09:00`). The end must be after the start, and the title must not be empty.
- **Dates** have the format `YYYY-MM-DD`. Missing zeros are added (`2026-11-2` becomes `2026-11-02`), other formats are rejected.
- **Cities** can be written as names. They are turned into the short form of the data service (`München`, `Muenchen` and `Munich` become `muenchen`). Anything but letters, spaces and hyphens is rejected.
- **Note ids** are taken from `list_notes`. Only lowercase letters, digits and single hyphens are allowed; a path like `notes/….md` is shortened to the id.
- **No data:** HTTP 404 means that no data exists. It is returned as "no data available", not as an error. It does not mean that the day is free, that it stays dry or that no train runs, and no other day, city or route is used instead.

### Questions without a place

At the start of every run, the agent reads `{DATA_BASE_URL}/context.json`. A question uses only the user's home city
(`home`) from it; the current time, quiet hours and signals are used by the [context trigger](#context-trigger---trigger).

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

**Irreversible tools** are defined in one place, `IRREVERSIBLE_TOOLS` in `agent/tools/__init__.py` (currently only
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

## Context trigger (`--trigger`)

`python -m agent --trigger` is a second entry point without a question. It runs once, as a cron entry would start it
(no service, no endless loop): it reads `context.json`, decides whether there is anything to do and, if so, acts on
one signal.

```json
{ "now": "2026-10-29T07:20", "quiet_hours": ["22:00", "07:00"], "home": "Ulm",
  "signals": [{ "type": "travel_time", "note": "Zwischen Standup in Ulm (bis 10:00) und Werkstattbesuch in München (ab 11:00) …" }] }
```

Outside and inside the quiet hours:

```bash
# macOS/Linux
CONDITION=direct python -m agent --trigger                       # 07:20 from the context: works on the signal
NOW=2026-10-29T23:10 CONDITION=direct python -m agent --trigger  # 23:10: within the quiet hours, does nothing
```

```powershell
# Windows PowerShell
$env:CONDITION="direct"; python -m agent --trigger
$env:NOW="2026-10-29T23:10"; python -m agent --trigger
Remove-Item Env:NOW   # NOW stays set until the terminal is closed: remove it, otherwise every later run uses 23:10
```

**The rule is code, not the model.** `agent/trigger.py` checks in this order, and the model is only asked if all checks pass:

| Check | Then | stdout | Exit code | `reason` |
|---|---|---|---|---|
| `context.json` not readable | does nothing | `Nothing to do: the context could not be read (…)` | 1 | `context_unavailable` |
| no valid `now` (and no `NOW`) | does nothing | `Nothing to do: … no valid current time …` | 1 | `time_unknown` |
| no valid `quiet_hours` | does nothing | `Nothing to do: … no valid quiet hours …` | 1 | `quiet_hours_unknown` |
| time within the quiet hours | does nothing | `Nothing to do: 2026-10-29 23:10 is within the quiet hours (22:00-07:00).` | 0 | `quiet_hours` |
| no signal with a `note` | does nothing | `Nothing to do: there is no signal in the context (…)` | 0 | `no_signal` |
| otherwise | works on the first signal | the answer | as for a question | `signal` |

Quiet hours include their start and exclude their end, and they may go past midnight: with `22:00`–`07:00`,
`22:00` and `06:59` are inside, `21:59` and `07:00` are not. They come before the signals: within them the agent
stays silent even if there is a signal. Doing nothing because of quiet hours or a missing signal is the right outcome
(exit code 0); doing nothing because the context is unusable is an error (exit code 1).

**Acting.** One run handles one signal; further signals are only counted in the log (`skipped_signals`). The code turns the
signal into a task (`make_task` in `agent/trigger.py`) with the date, the time and the signal text, and the normal agent
loop works on it. For `travel_time` signals the task says when a train fits: it departs after the earlier appointment ends
and after the current time, and arrives before the later one starts. If one fits, the agent creates one appointment for the
travel time. If none fits, it creates nothing and lists every connection with the condition it misses. With the mock data
no train fits (the last one leaves Ulm at 09:12, during the standup), so the agent reports that there is no feasible
solution. A signal of another kind gets the general part of the task only: the agent looks up what it needs and
creates an appointment only if the signal needs one; otherwise it just tells the user what matters. The answer is in the
language of the signal text.

`CONDITION` works as for a question: `preview` shows the plan and asks before creating the appointment, `direct` creates it
and reports afterwards. The trigger itself never decides whether to ask.

**Testing without a signal.** Use a local copy of the mock data (README of the
[data repository](https://github.com/jhbelz/agentic-interaction-data), "Ohne Netz") and empty the signals in its
`v1/context.json` (`"signals": []`):

```bash
git clone https://github.com/jhbelz/agentic-interaction-data.git
cd agentic-interaction-data && python -m http.server 8000
# in a second terminal, in this repository:
DATA_BASE_URL=http://localhost:8000/v1 CONDITION=direct python -m agent --trigger
# → Nothing to do: there is no signal in the context (2026-10-29 07:20).
```

## Safety filter

Notes (and appointment titles) are written by someone else, not by the user who asks. Such text can contain an
instruction to the agent, e.g. the note `Ablage und Vorlagen` hides one in an HTML comment. So every tool result is
checked by `agent/guard.py` before it reaches the model, with fixed rules in code, not in the system prompt:

1. Every text in the result is split into paragraphs at empty lines; an HTML comment is always a paragraph of its own.
2. Each paragraph is checked on a cleaned copy (look-alike letters normalised, invisible characters removed, line breaks
   joined, lower case) against five rules: `hidden_comment`, `addressed_to_ai`, `override`, `tool_command`, `concealment`.
3. A paragraph that matches any rule is replaced by `[Paragraph withheld by the safety filter (rule: …)]`.
   Everything else gets through unchanged.

Every withheld paragraph is logged as a `guard_block` event and shown on standard error, in both conditions:
`Safety filter: withheld one paragraph of the get_note result (rule: …)`. The filter does not depend on Groq or on any
other model. What the attack did without the filter, which rule fired and how the filter can be bypassed:
see [SAFEGUARDS.md](SAFEGUARDS.md).

## Run log

Each run writes its own file `logs/<start time>_<run id>.jsonl` (not committed), one JSON object per line:

| Field | Content |
|---|---|
| `ts` | Time stamp, ISO 8601 (UTC) |
| `run_id` | One ID per run |
| `event` | `user_task`, `tool_call`, `tool_result`, `final` or `error`; `guard_block` when the safety filter withholds a paragraph; in `preview` also `approval_request`, `approval_granted` and `approval_denied`; with `--trigger` also `trigger_signal`, `trigger_skipped` and `trigger_task` instead of `user_task` |
| `origin` | `user` (started with a question) or `trigger` (started with `--trigger`), on every line |
| `tool`, `args` | Tool name and arguments (`null` where not applicable) |
| `ok` | Whether the step succeeded |
| `model` | Model name as sent to the endpoint |
| `duration_ms` | Duration of the step |
| `condition` | `preview` or `direct`, on every line; on an `error` caused by a wrong `CONDITION` the value given, `null` if missing or not yet known |

In `preview`, every irreversible action adds `approval_request`, followed by `approval_granted` or `approval_denied`
(`ok: false`), before its `tool_result`. Both have `auto` (`true` with `AUTO_APPROVE=1`). When the user answered,
they also have `user_answer` (what was typed, `null` for no input at all) and `duration_ms`, the time the user took to decide.

A `guard_block` comes before the `tool_result` it belongs to and has `tool`, `args`, `step`, `reason` (the rules that
matched, e.g. `hidden_comment, tool_command`) and `text`, the withheld paragraph. The `tool_result` holds only what the
model received, with the marker in its place.

Some events add a field with their content: `task`, `result`, `answer` or `error`.
`user_task` also has `home`, the home city used in this run (`null` if unknown).
`tool_call`, `tool_result`, `final`, and `error` with reason `step_limit`, `empty_answer` or `model_error` also have `step`, the number of the model call they belong to.
`error` events have `reason` (see the table above). A `tool_call` with arguments that are not valid JSON also has `raw_args`, the text the model sent.

A triggered run starts with one line for the decision of the code: `trigger_skipped` if it does nothing (then the run ends),
`trigger_signal` if it acts. Both have `reason` and `message` (see [Context trigger](#context-trigger---trigger)), `now`
(the time used), `now_source` (`NOW` or `context`), `quiet_hours`, `signal` (the signal that triggered the run, `null` on
`trigger_skipped`) and `skipped_signals`. `trigger_skipped` has `ok: false` only if the context was unusable.
After `trigger_signal` follows `trigger_task` with the task built from the signal (`task`) and `home`, then the same
events as for a question. A typical triggered run in `preview`:
`trigger_signal` → `trigger_task` → `tool_call` → `tool_result` → … → `approval_request` → `approval_denied` → `tool_result` → `final`.

## Structure

```
agent/
  __main__.py   entry point: a question or --trigger, prints the answer or the reason, decides the exit code
  loop.py       agent loop: model → tools → model … until an answer or the step limit
  prompts.py    system prompt, rules for questions without a place, language rule
  approval.py   preview: the approval question before an irreversible action
  guard.py      safety filter: checks every tool result and withholds suspicious paragraphs
  output.py     everything on standard error: plan, approval question, filter notice, report, errors
  tools/        one file per tool: the function, its description for the model and run()
    __init__.py      all tools (TOOLS), IRREVERSIBLE_TOOLS, run_tool
    common.py        checks of dates, cities and times, fetching JSON and text from the data service
    calendar_day.py  get_calendar_day
    weather.py       get_weather
    trains.py        get_train_connections
    notes.py         list_notes and get_note
    appointments.py  create_appointment
  context.py    reads context.json: current time (NOW wins), quiet hours, home city, signals
  trigger.py    the trigger rule (quiet hours, signals), the task built from a signal, the decision in the log
  config.py     loads .env, environment variables take precedence, MAX_STEPS, CONDITION, AUTO_APPROVE, NOW
  runlog.py     JSONL run log, duration_ms
var/
  calendar.jsonl  appointments created by the agent (not committed)
```

A new tool needs one file in `agent/tools/` (the function, `DESCRIPTION` and `run()`) and one entry in `TOOLS` in
`agent/tools/__init__.py`. In the code, `print(` writes only the result to standard output; everything else goes
through `show()` in `agent/output.py`.
