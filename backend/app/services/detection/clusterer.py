"""Density-based clustering (DBSCAN) of reports on their times.

DBSCAN has two parameters: eps, the neighbourhood distance, and the number of points that make a neighbourhood
dense. Here eps is the time window and two reports are enough. On a single axis, DBSCAN with these values gives
the same groups as sorting the reports and starting a new group wherever the gap to the previous one is longer
than eps, which is what this function does. A lone report, which DBSCAN calls noise, comes back as a group of one.
"""

from collections.abc import Iterable
from datetime import timedelta

from app.models import Report


def group_by_time(reports: Iterable[Report], eps: timedelta) -> list[list[Report]]:
    groups: list[list[Report]] = []
    for report in sorted(reports, key=lambda r: (r.created_at, r.id)):
        if groups and report.created_at - groups[-1][-1].created_at <= eps:
            groups[-1].append(report)
        else:
            groups.append([report])
    return groups
