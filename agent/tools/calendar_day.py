"""Tool get_calendar_day: the appointments of one day from the mock data."""
from agent.config import Config
from agent.tools.common import clean_date, fetch_json, invalid_date, unexpected_format


def get_calendar_day(data_base_url: str, date: str) -> dict:
    """Fetch the appointments of one day. Never raises: problems come back as a result."""
    day = clean_date(date)
    if day is None:
        return invalid_date(date)

    reply = fetch_json(f"{data_base_url}/calendar/{day}.json", "Calendar service")
    if not reply["ok"]:
        return reply
    data = reply["data"]

    # No empty "events" list here, since the model would read that as "the day is free".
    if data is None:
        return {"ok": True, "date": day, "data_available": False,
                "note": "No calendar data exists for this date. This does NOT mean the day is free."}

    # The service is outside our control: a broken answer becomes a result, not a crash
    try:
        result = {"ok": True, "date": data["date"], "events": data["events"]}
    except (KeyError, TypeError):
        return unexpected_format("Calendar service")

    # An empty list is a free day, not missing data: say so, so the model does not mix up the two
    if not result["events"]:
        result["note"] = "Calendar data exists for this date and it has no appointments: the day is free."
    return result


def run(args: dict, config: Config) -> dict:
    """Called by the agent loop with the arguments the model wrote."""
    return get_calendar_day(config.data_base_url, args.get("date", ""))


# Description in the format the Chat Completions API expects.
# This is all the model knows about the tool, so it decides from this text when and how to call it.
DESCRIPTION = {
    "type": "function",
    "function": {
        "name": "get_calendar_day",
        "description": (
            "Returns all appointments in the user's calendar for one specific day, "
            "with start and end time, title and location. "
            "Use it whenever the user asks what is planned, scheduled or in the calendar on a date."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "The day to look up, in the format YYYY-MM-DD, e.g. 2026-10-29.",
                },
            },
            "required": ["date"],
        },
    },
}
