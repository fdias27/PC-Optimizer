BALANCED = "381b4222-f694-41f0-9685-ff5bb260df2e"
HIGH = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"
SAVER = "a1841308-3541-4fab-bc81-f71556f20b4a"


def recommend(plans, source, goal):
    if goal == "Battery life":
        choices = [SAVER, BALANCED]
        reason = "Prioritize lower energy use."
    elif source == "On battery":
        choices = [BALANCED, SAVER]
        reason = "Balance performance with battery life."
    elif goal == "Performance" and source == "Plugged in":
        choices = [HIGH, BALANCED]
        reason = "Prioritize responsiveness. Higher power use is possible."
    else:
        choices = [BALANCED]
        reason = "Suitable for everyday use."

    available = {p["guid"]: p for p in plans}
    for guid in choices:
        if guid in available:
            return available[guid], reason if guid == choices[0] else "Preferred plan unavailable. This is an alternative."
    return None, "No matching standard plan is available. Keep your current plan or choose manually."
