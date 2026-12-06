"""db.py - database access logic (one function: fetch readings from one database)."""
import sqlite3
from datetime import datetime, timezone

import config


def _to_dt(v):
    if isinstance(v, datetime):
        d = v
    elif isinstance(v, (int, float)):
        return datetime.fromtimestamp(v, timezone.utc)
    else:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def fetch_readings(url, device_ids, sensor, start, end):
    """Return [(timestamp, device_id, value)] with start <= timestamp < end, oldest first."""
    if not device_ids:
        return []
    if not url:
        raise RuntimeError("database URL not set (see config.py)")
    c, t = config.COLUMNS, config.TABLE
    if url.startswith("sqlite:///"):
        conn, ph = sqlite3.connect(url[len("sqlite:///"):]), "?"
        lo, hi = start.isoformat(), end.isoformat()
    else:
        import psycopg2
        conn, ph = psycopg2.connect(url, connect_timeout=10), "%s"
        lo, hi = start, end
    marks = ",".join([ph] * len(device_ids))
    sql = (f'SELECT "{c["time"]}", "{c["device"]}", "{c["value"]}" FROM "{t}" '
           f'WHERE "{c["sensor"]}" = {ph} AND "{c["device"]}" IN ({marks}) '
           f'AND "{c["time"]}" >= {ph} AND "{c["time"]}" < {ph} ORDER BY "{c["time"]}"')
    try:
        cur = conn.cursor()
        cur.execute(sql, [sensor, *device_ids, lo, hi])
        return [(_to_dt(ts), dev, float(val)) for ts, dev, val in cur.fetchall() if val is not None]
    finally:
        conn.close()
