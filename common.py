"""common.py - shared by client and server: query matching + message framing.

Messages are length-prefixed (4-byte big-endian length, then UTF-8 text) so
replies larger than one recv() buffer arrive intact.
"""
import re
import struct

QUERIES = {
    1: "What is the average moisture inside our kitchen fridges in the past hours, week and month?",
    2: "What is the average water consumption per cycle across our smart dishwashers in the past hour, week and month?",
    3: "Which house consumed more electricity in the past 24 hours, and by how much?",
}
REJECT_MSG = "Sorry, this query cannot be processed. Please try one of the supported queries."


def _normalize(text):
    text = re.sub(r"[^a-z0-9 ]", " ", text.lower())
    text = re.sub(r"\bhours\b", "hour", text)       # Q1 says "past hours"
    return " ".join(text.split())


_LOOKUP = {_normalize(q): n for n, q in QUERIES.items()}


def match_query(text):
    """Return 1, 2 or 3 if text is one of the three supported queries, else None."""
    return _LOOKUP.get(_normalize(text))


def send_msg(sock, text):
    data = text.encode("utf-8")
    sock.sendall(struct.pack(">I", len(data)) + data)


def _recv_exact(sock, n):
    buf = b""
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def recv_msg(sock):
    """Return the next message as str, or None if the peer closed the connection."""
    header = _recv_exact(sock, 4)
    if header is None:
        return None
    body = _recv_exact(sock, struct.unpack(">I", header)[0])
    return None if body is None else body.decode("utf-8", errors="replace")
