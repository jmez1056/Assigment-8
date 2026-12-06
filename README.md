# CECS 327 Assignment 8 - Distributed End-to-End IoT System

**Team:** [Student 1 name] (House A) and [Student 2 name] (House B)

Two students = two smart houses (A and B). Each has their own DataNiz account, devices and NeonDB.
A TCP client/server (from Assignment 5/6) answers three fixed queries over both houses.

## Files
| File | Purpose |
|---|---|
| `tcp_client.py` | Accepts only the 3 supported queries, rejects anything else, shows the server's answer |
| `tcp_server.py` | Validates the query, runs it through the query engine, returns one final answer |
| `query_engine.py` | Distributed query processing, completeness check, merge, calculations, PST/imperial output |
| `db.py` | Database access (PostgreSQL / NeonDB via psycopg2) |
| `config.py` | Table/column names, sensor names, voltage, timezone, DB URLs (from environment variables) |
| `metadata.json` | Per-device metadata (house, type, location) + the sharing start time |
| `common.py` | Query matching and length-prefixed message framing, shared by client and server |
| `test_logic.py` | Self-contained test using two fake databases that mimic forward-only sharing |

## Setup
1. `pip install -r requirements.txt` (Python 3.9+; `tzdata` is needed on Windows for time zones)
2. Set connection strings as environment variables (never commit them):
   ```
   export LOCAL_DB_URL='postgresql://user:password@host/db?sslmode=require'   # my NeonDB
   export PEER_DB_URL='postgresql://user:password@host/db?sslmode=require'    # teammate's NeonDB (read access)
   ```
3. Edit `config.py` (`TABLE`, `COLUMNS`, `SENSOR_NAMES`, `SAMPLE_INTERVAL_S`) to match the table DataNiz created.
4. Edit `metadata.json`: device IDs/names, house, type, location, and `peer_data_shared_since`
   (UTC time the teammate's sharing to you began = earliest teammate row in YOUR database).
5. `python test_logic.py` should print `ALL TESTS PASSED` (needs no database).

## Run
```
python tcp_server.py     # enter a port
python tcp_client.py     # enter the server IP and port, then type one of the 3 queries (or 'quit')
```
Supported queries:
1. What is the average moisture inside our kitchen fridges in the past hours, week and month?
2. What is the average water consumption per cycle across our smart dishwashers in the past hour, week and month?
3. Which house consumed more electricity in the past 24 hours, and by how much?

Anything else prints: "Sorry, this query cannot be processed. Please try one of the supported queries."

## How it works
**Connecting to sources.** `db.fetch_readings()` opens a connection to the database URL it is given: the local
NeonDB for every query, and the peer's NeonDB only when needed.

**Distributed, partially replicated data (forward-only sharing).** The local DB holds all of my house's data plus
the teammate's data from the sharing start time onward. The peer DB holds the teammate's complete original data.
Nothing is exported or merged into a central database.

**Query completeness.** For each time window `[start, end)`: if `start >= peer_data_shared_since`, the local DB
already has both houses and answers alone. Otherwise the engine fetches the missing slice
`[start, shared_since)` of the teammate's devices from the peer DB and merges it with the local rows. That slice
ends exactly at the sharing time, so no record is counted twice. If the peer DB is unreachable the answer is
labeled **PARTIAL RESULT**. Every answer prints a "Data coverage" line saying which path was used.

**Data structure.** Each source returns rows sorted by timestamp; they are combined with a heap-based k-way merge
(`heapq.merge`), which keeps the result time-ordered in O(n log k) without re-sorting. House ownership is kept on
every record `(timestamp, house, device_id, value)`.

**DataNiz metadata.** `metadata.json` maps each `device_id` to house, device name, type and location. It is used to
pick the relevant devices per query (kitchen fridges, dishwashers), tag every record with its house, tell
local from shared rows (a peer-house row is only trusted from the sharing time onward), and decide whether a
window is complete.

**DataNiz sharing.** Teammate shares selected devices in DataNiz; future readings arrive in the other student's
database. Sharing was enabled after both students had local-only data, so there is a pre- and post-sharing period.

## Calculations and assumptions
- Timestamps are assumed stored in UTC and displayed in Pacific time (PST/PDT) via `zoneinfo`.
- Water: liters to gallons, gallons = liters / 3.78541. The reading is treated as water used per cycle, and the
  query reports the mean of readings.
- Moisture is reported as percent relative humidity (no imperial conversion applies).
- Electricity: energy (kWh) = sum(amps x 120 V x dt) / 3,600,000, where dt is the time to the next reading from the
  same device, capped at `MAX_GAP_S`, so gaps in the data do not inflate usage. The last reading uses
  `SAMPLE_INTERVAL_S`. This assumes a constant 120 V and unity power factor.
- A house is flagged as "unusually high" if it used more than 25% more than the other (`UNUSUAL_RATIO`).
- "Week" = 7 days and "month" = 30 days.

## Running from VS Code / Windows (PowerShell)
```
cd <project folder>
pip install -r requirements.txt
$env:LOCAL_DB_URL = "postgresql://user:password@host/db?sslmode=require"
$env:PEER_DB_URL  = "postgresql://user:password@host/db?sslmode=require"
python tcp_server.py        # terminal 1
python tcp_client.py        # terminal 2 (use 127.0.0.1 if both run on one computer)
```
On macOS/Linux use `export LOCAL_DB_URL=...` instead of `$env:`.

## Limitations
- Column names and sensor strings in `config.py` must match the real DataNiz table.
- Device IDs must be the same in both databases for the same physical device.
- The teammate's DB credentials are needed for the PEER_DB_URL (use a read-only role if possible).
