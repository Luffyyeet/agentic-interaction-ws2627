"""All tools of the agent. Each tool is one file with its function, its description for the model and run().

A new tool needs its own file and one more entry in TOOLS (notes.py holds two tools).
"""
from agent.config import Config
from agent.tools import appointments, calendar_day, notes, trains, weather

# All tools the agent offers: name -> (description for the model, function that runs it)
TOOLS = {
    "get_calendar_day": (calendar_day.DESCRIPTION, calendar_day.run),
    "get_weather": (weather.DESCRIPTION, weather.run),
    "get_train_connections": (trains.DESCRIPTION, trains.run),
    "list_notes": (notes.LIST_DESCRIPTION, notes.run_list),
    "get_note": (notes.GET_DESCRIPTION, notes.run_get),
    "create_appointment": (appointments.DESCRIPTION, appointments.run),
}
TOOL_DESCRIPTIONS = [description for description, _ in TOOLS.values()]

# The only place that says which tools change something that cannot be taken back.
# The approval step looks at these tools only; all others always run without asking.
IRREVERSIBLE_TOOLS = {"create_appointment"}


def is_irreversible(name: str) -> bool:
    return name in IRREVERSIBLE_TOOLS


def run_tool(name: str, args: dict, config: Config) -> dict:
    """Execute the tool the model asked for. Bad requests come back as a result, not a crash."""
    if name not in TOOLS:
        return {"ok": False, "error": f"Unknown tool '{name}'."}
    _, function = TOOLS[name]
    try:
        return function(args, config)
    except Exception as error:
        # A crash inside one tool ends only this step, not the whole run
        return {"ok": False, "error": f"Tool '{name}' failed: {error!r}"}
