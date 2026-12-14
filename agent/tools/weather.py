"""Tool get_weather: the forecast for one city and day from the mock data."""
from agent.config import Config
from agent.tools.common import clean_city, clean_date, fetch_json, invalid_city, invalid_date, unexpected_format


def get_weather(data_base_url: str, city: str, date: str) -> dict:
    """Fetch the weather forecast for one city and day. Never raises: problems come back as a result."""
    place = clean_city(city)
    if place is None:
        return invalid_city(city)
    day = clean_date(date)
    if day is None:
        return invalid_date(date)

    reply = fetch_json(f"{data_base_url}/weather/{place}/{day}.json", "Weather service")
    if not reply["ok"]:
        return reply
    data = reply["data"]

    if data is None:
        return {"ok": True, "city": city, "date": day, "data_available": False,
                "note": "No weather data exists for this city and date. The weather is unknown: "
                        "this does NOT mean that it stays dry. Do not use another day or city instead."}

    try:
        return {
            "ok": True,
            "city": data["city"],
            "date": data["date"],
            "condition": data["condition"],
            "temp_c": data["temp_c"],
            "rain_probability": data["rain_probability"],
            "wind_kmh": data["wind_kmh"],
        }
    except (KeyError, TypeError):
        return unexpected_format("Weather service")


def run(args: dict, config: Config) -> dict:
    """Called by the agent loop with the arguments the model wrote."""
    return get_weather(config.data_base_url, args.get("city", ""), args.get("date", ""))


# Description for the model (see calendar_day.py)
DESCRIPTION = {
    "type": "function",
    "function": {
        "name": "get_weather",
        "description": (
            "Returns the weather forecast for one city on one day: condition, temperature in °C (temp_c), "
            "rain probability from 0 to 1 (rain_probability, 0.6 means 60 %) and wind in km/h (wind_kmh). "
            "It covers the whole day, there are no values for single hours. "
            "Use it whenever the user asks about the weather, rain, an umbrella or what to wear."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "city": {
                    "type": "string",
                    "description": "Name of the city only, without station or country, e.g. Ulm or München.",
                },
                "date": {
                    "type": "string",
                    "description": "The day of the forecast, in the format YYYY-MM-DD, e.g. 2026-10-29.",
                },
            },
            "required": ["city", "date"],
        },
    },
}
