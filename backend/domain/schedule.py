from datetime import timedelta, timezone

LOCAL_ZONE = timezone(timedelta(hours=8), name="CST")


def is_open_at(stop, eta):
    if stop["status"] != "open_listed":
        return False
    arrival = eta.astimezone(LOCAL_ZONE)
    minute = arrival.hour * 60 + arrival.minute
    opens, closes = stop["opens_minute"], stop["closes_minute"]
    if opens > closes:
        return minute >= opens or minute < closes
    return opens <= minute < closes
