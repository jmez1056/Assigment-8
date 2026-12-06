"""query_engine.py - distributed query processing over a partially replicated dataset.

Data layout (forward-only DataNiz sharing):
  LOCAL DB : all of MY house's data  +  teammate's data only from `shared_since` onward
  PEER  DB : all of the TEAMMATE's own data (their original database)

Completeness rule for a query window [start, end):
  start >= shared_since  -> local DB already holds both houses -> answer locally
  start <  shared_since  -> local DB lacks teammate data for [start, shared_since)
                            -> fetch exactly that slice from the peer DB and merge
The peer slice ends at shared_since, so no record can be counted twice.
"""
import heapq
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import config
from db import fetch_readings

WINDOWS = [("past hour", timedelta(hours=1)), ("past week", timedelta(days=7)), ("past month", timedelta(days=30))]
TZ = ZoneInfo(config.DISPLAY_TZ)


def pst(dt):
    return dt.astimezone(TZ).strftime("%b %d %I:%M %p %Z")


def gather(meta, sensor_key, devices, start, end):
    """Return (records, coverage). records = [(ts, house, device_id, value)] merged in time order."""
    sensor = config.SENSOR_NAMES[sensor_key]
    house_of = {d["device_id"]: d["house"] for d in devices}
    cut = meta.shared_since

    # 1) local database: own history + replicated peer data
    local_rows = fetch_readings(config.LOCAL_DB_URL, list(house_of), sensor, start, end)
    local = [(ts, house_of[dev], dev, v) for ts, dev, v in local_rows
             if house_of[dev] == meta.local_house or ts >= cut]       # drop any pre-sharing peer rows
    streams = [local]
    cov = {"complete": True, "used_peer_db": False,
           "note": "window is after sharing began - local database is complete"}

    # 2) window reaches before sharing began -> pull the missing peer history from the peer DB
    if start < cut:
        peer_ids = [i for i, h in house_of.items() if h == meta.peer_house]
        cov["used_peer_db"] = True
        try:
            rows = fetch_readings(config.PEER_DB_URL, peer_ids, sensor, start, min(end, cut))
            streams.append([(ts, house_of[dev], dev, v) for ts, dev, v in rows])
            cov["note"] = (f"window starts before sharing ({pst(cut)}) - fetched missing "
                           f"{meta.peer_house} history from peer database ({len(rows)} rows)")
        except Exception as err:                                      # peer DB unreachable
            cov["complete"] = False
            cov["note"] = f"PARTIAL RESULT - peer database unavailable ({err})"

    # 3) k-way merge of the already time-sorted streams (heap-based)
    return list(heapq.merge(*streams, key=lambda r: r[0])), cov


def _avg_by_house(records):
    s, n = defaultdict(float), defaultdict(int)
    for _, house, _, v in records:
        s[house] += v
        n[house] += 1
    return s, n


def _average_report(meta, title, sensor_key, devices, unit_label, convert):
    now = datetime.now(timezone.utc)
    lines = [title, f"Generated {pst(now)}", ""]
    for label, span in WINDOWS:
        recs, cov = gather(meta, sensor_key, devices, now - span, now)
        s, n = _avg_by_house(recs)
        lines.append(f"{label.capitalize()} ({pst(now - span)} to {pst(now)}):")
        if not n:
            lines.append("  no data in this window")
        else:
            lines.append(f"  Combined average: {convert(sum(s.values()) / sum(n.values())):.2f} {unit_label}"
                         f"  ({sum(n.values())} readings)")
            for h in sorted(n):
                lines.append(f"    House {h}: {convert(s[h] / n[h]):.2f} {unit_label}  ({n[h]} readings)")
        lines.append(f"  Data coverage: {cov['note']}")
        lines.append("")
    return "\n".join(lines).rstrip()


def query_moisture(meta):
    devs = meta.devices_where(device_type="refrigerator", location="kitchen")
    return _average_report(meta, "Average moisture inside kitchen fridges", "moisture", devs, "% RH", lambda x: x)


def query_water(meta):
    devs = meta.devices_where(device_type="dishwasher")
    return _average_report(meta, "Average water consumption per cycle (smart dishwashers)", "water", devs,
                           "gal/cycle", lambda liters: liters / config.LITERS_PER_GALLON)


def energy_kwh(series):
    """Integrate current readings: kWh = sum(I * V * dt) / 3.6e6, dt = time until next reading (capped)."""
    total = 0.0
    for i, (ts, amps) in enumerate(series):
        dt = (series[i + 1][0] - ts).total_seconds() if i + 1 < len(series) else config.SAMPLE_INTERVAL_S
        total += amps * config.VOLTAGE * min(dt, config.MAX_GAP_S) / 3_600_000
    return total


def query_electricity(meta):
    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=24)
    devs = meta.devices_where(device_type="refrigerator") + meta.devices_where(device_type="dishwasher")
    recs, cov = gather(meta, "current", devs, start, now)

    by_dev = defaultdict(list)
    for ts, house, dev, amps in recs:                       # records are already time-ordered
        by_dev[(house, dev)].append((ts, amps))
    name = {d["device_id"]: d["device_name"] for d in devs}
    house_kwh, lines = defaultdict(float), []
    for (house, dev), series in sorted(by_dev.items()):
        e = energy_kwh(series)
        house_kwh[house] += e
        lines.append(f"    House {house} - {name[dev]}: {e:.3f} kWh")

    a, b = meta.local_house, meta.peer_house
    out = ["Electricity consumption, past 24 hours", f"Window: {pst(start)} to {pst(now)}",
           f"Assumptions: {config.VOLTAGE:.0f} V mains, energy = sum(amps x volts x seconds) / 3,600,000", ""]
    out += [f"  House {h}: {house_kwh[h]:.3f} kWh" for h in (a, b)]
    hi, lo = (a, b) if house_kwh[a] >= house_kwh[b] else (b, a)
    diff = house_kwh[hi] - house_kwh[lo]
    pct = f" ({diff / house_kwh[lo] * 100:.1f}% more)" if house_kwh[lo] > 0 else ""
    out += ["", f"  House {hi} consumed more: by {diff:.3f} kWh{pct}.", "  Per-device breakdown:"] + lines
    if house_kwh[lo] > 0 and house_kwh[hi] / house_kwh[lo] > config.UNUSUAL_RATIO:
        out.append(f"  Note: House {hi} used over {int((config.UNUSUAL_RATIO - 1) * 100)}% more than House {lo} - "
                   "possible unusually high consumption.")
    out.append(f"  Data coverage: {cov['note']}")
    return "\n".join(out)


HANDLERS = {1: query_moisture, 2: query_water, 3: query_electricity}
