from dataclasses import dataclass
from datetime import timedelta
from math import hypot


@dataclass(frozen=True)
class Insertion:
    segment: int
    eta: timedelta
    detour_km: float


def distance(a, b):
    return hypot(a["east_km"] - b["east_km"], a["north_km"] - b["north_km"])


def best_insertion(waypoints, stop, speed_kph):
    covered = 0.0
    insertions = []
    for index, (start, finish) in enumerate(zip(waypoints, waypoints[1:])):
        segment_km = distance(start, finish)
        outbound = distance(start, stop)
        detour = max(0., outbound + distance(stop, finish) - segment_km)
        eta = timedelta(hours=(covered + outbound) / speed_kph)
        insertions.append(Insertion(index, eta, detour))
        covered += segment_km
    return min(insertions, key=lambda item: (item.detour_km, item.eta, item.segment))
