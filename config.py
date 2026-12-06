"""config.py - everything environment-specific lives here (no secrets in code).

Set connection strings as environment variables, never commit them:
    LOCAL_DB_URL  this student's NeonDB (own data + teammate data after sharing)
    PEER_DB_URL   teammate's NeonDB (their original, complete data)
Postgres URLs: postgresql://user:password@host/db?sslmode=require
(For tests, sqlite:///path/to/file.db is also accepted.)
"""
import json
import os

LOCAL_DB_URL = os.getenv("LOCAL_DB_URL")
PEER_DB_URL = os.getenv("PEER_DB_URL")
METADATA_FILE = os.getenv("METADATA_FILE", os.path.join(os.path.dirname(__file__), "metadata.json"))

# ---- TODO: set these to what DataNiz actually created in NeonDB -----------
# Run:  SELECT column_name FROM information_schema.columns WHERE table_name='<table>';
TABLE = os.getenv("SENSOR_TABLE", "sensor_data")
COLUMNS = {"time": "timestamp", "device": "device_id", "sensor": "sensor_name", "value": "value"}
# logical sensor -> the string stored in the sensor column
SENSOR_NAMES = {"moisture": "moisture", "current": "ammeter", "water": "water"}
STORED_TZ = "UTC"            # timestamps in the DB are assumed to be UTC
# ---------------------------------------------------------------------------

DISPLAY_TZ = "America/Los_Angeles"   # results shown in Pacific time (PST in winter)
VOLTAGE = 120.0              # assumed mains voltage for P = V * I
SAMPLE_INTERVAL_S = 15       # your DataNiz publish interval (used for the last sample)
MAX_GAP_S = 60               # cap on time credited to one reading (guards against data gaps)
LITERS_PER_GALLON = 3.78541
UNUSUAL_RATIO = 1.25         # flag a house using >25% more than the other


class Metadata:
    def __init__(self, path):
        with open(path) as f:
            raw = json.load(f)
        self.local_house = raw["local_house"]
        self.peer_house = raw["peer_house"]
        self.shared_since = _parse(raw["peer_data_shared_since"])
        self.devices = raw["devices"]

    def devices_where(self, **match):
        return [d for d in self.devices if all(d.get(k) == v for k, v in match.items())]


def _parse(text):
    from datetime import datetime, timezone
    d = datetime.fromisoformat(text.replace("Z", "+00:00"))
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def load_metadata():
    return Metadata(METADATA_FILE)
