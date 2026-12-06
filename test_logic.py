"""test_logic.py - builds two fake sqlite databases that mimic forward-only DataNiz sharing and
checks the distributed engine against ground truth. Run: python test_logic.py"""
import json, os, random, sqlite3, tempfile, threading, socket
from datetime import datetime, timedelta, timezone

tmp = tempfile.mkdtemp()
A, B = os.path.join(tmp, "a.db"), os.path.join(tmp, "b.db")
os.environ.update(LOCAL_DB_URL=f"sqlite:///{A}", PEER_DB_URL=f"sqlite:///{B}",
                  METADATA_FILE=os.path.join(tmp, "meta.json"))
now = datetime.now(timezone.utc)
cut = now - timedelta(hours=2)                      # sharing began 2h ago
devs = [("fA", "A", "refrigerator", "kitchen"), ("dA", "A", "dishwasher", "kitchen"),
        ("fB", "B", "refrigerator", "kitchen"), ("dB", "B", "dishwasher", "kitchen")]
json.dump({"local_house": "A", "peer_house": "B", "peer_data_shared_since": cut.isoformat(),
           "devices": [dict(device_id=i, device_name=i, house=h, device_type=t, location=l) for i, h, t, l in devs]},
          open(os.environ["METADATA_FILE"], "w"))

import config, query_engine as qe, common
random.seed(1)
full, sensors = [], {"refrigerator": [("moisture", 50, 5), ("ammeter", 1.0, 0.3)], "dishwasher": [("water", 12, 2), ("ammeter", 8, 1)]}
for dev, house, typ, _ in devs:
    t = now - timedelta(hours=5)
    while t < now - timedelta(seconds=5):
        for s, mu, sd in sensors[typ]:
            full.append((t.isoformat(), dev, s, random.gauss(mu * (1.5 if house == "B" and s == "ammeter" else 1), sd), house))
        t += timedelta(seconds=15)
for path, own in ((A, "A"), (B, "B")):
    c = sqlite3.connect(path); c.execute("CREATE TABLE sensor_data(timestamp TEXT, device_id TEXT, sensor_name TEXT, value REAL)")
    # own history in full; the other house's rows only from the sharing time onward (forward-only)
    c.executemany("INSERT INTO sensor_data VALUES(?,?,?,?)",
                  [r[:4] for r in full if r[4] == own or r[0] >= cut.isoformat()]); c.commit(); c.close()

meta = config.load_metadata()
# --- Q1 over the past WEEK needs peer history; compare with ground truth
recs, cov = qe.gather(meta, "moisture", meta.devices_where(device_type="refrigerator", location="kitchen"), now - timedelta(days=7), now)
truth = [r[3] for r in full if r[2] == "moisture"]
assert cov["used_peer_db"] and abs(len(recs) - len(truth)) == 0, (len(recs), len(truth))
assert abs(sum(r[3] for r in recs) / len(recs) - sum(truth) / len(truth)) < 1e-9
# --- past HOUR is after sharing -> must not touch peer DB
_, cov1 = qe.gather(meta, "moisture", meta.devices_where(device_type="refrigerator"), now - timedelta(hours=1), now)
assert not cov1["used_peer_db"] and cov1["complete"]
# --- records are time-ordered and no duplicates
assert all(recs[i][0] <= recs[i + 1][0] for i in range(len(recs) - 1)) and len({(r[0], r[2]) for r in recs}) == len(recs)
# --- peer DB down -> flagged partial
good = config.PEER_DB_URL; config.PEER_DB_URL = "sqlite:////nonexistent/x.db"
_, covp = qe.gather(meta, "moisture", meta.devices_where(device_type="refrigerator"), now - timedelta(days=7), now)
assert not covp["complete"]; config.PEER_DB_URL = good
# --- client-side validation
assert common.match_query(common.QUERIES[1]) == 1 and common.match_query(common.QUERIES[2].lower().rstrip("?")) == 2 and common.match_query("average water consumption") is None
assert common.match_query("what's the weather?") is None
# --- end to end over a real TCP socket
import tcp_server
srv = socket.socket(); srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); srv.bind(("127.0.0.1", 0)); srv.listen()
def serve():
    conn, addr = srv.accept(); tcp_server.handle_client(conn, addr, meta)
threading.Thread(target=serve, daemon=True).start()
cl = socket.create_connection(srv.getsockname())
for q in (common.QUERIES[1], common.QUERIES[2], common.QUERIES[3], "hello"):
    common.send_msg(cl, q); print("=" * 70, "\nQ:", q, "\n" + common.recv_msg(cl))
cl.close(); print("\nALL TESTS PASSED")
