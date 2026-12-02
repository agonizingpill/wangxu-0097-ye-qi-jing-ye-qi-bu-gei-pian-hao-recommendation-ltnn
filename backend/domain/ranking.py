from domain.geometry import best_insertion
from domain.schedule import is_open_at

DETOUR_COST = 0.75
RESULT_LIMIT = 10


def rank_stops(profile, route, stops, departure, boosts):
    ranked = []
    for stop in stops:
        insertion = best_insertion(route["waypoints"], stop, route["speed_kph"])
        eta = departure + insertion.eta
        if insertion.detour_km > profile["max_detour_km"] or not is_open_at(stop, eta):
            continue
        baseline = profile[f"{stop['category']}_weight"]
        boost = boosts.get(stop["category"], 0.)
        ranked.append({
            "stop_code": stop["code"], "eta": eta, "detour_km": insertion.detour_km,
            "score": baseline + boost - DETOUR_COST * insertion.detour_km,
            "baseline": baseline, "feedback_boost": boost,
        })
    ranked.sort(key=lambda row: (-row["score"], row["detour_km"], row["stop_code"]))
    return ranked[:RESULT_LIMIT], len(ranked)
