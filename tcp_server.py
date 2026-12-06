"""tcp_server.py - TCP server for the distributed IoT system (CECS 327, Assignment 8).

Extends the Assignment 5/6 server: instead of echoing text, it validates the query,
runs it through the distributed query engine, and returns one final answer.
"""
import socket
import threading

from common import REJECT_MSG, match_query, recv_msg, send_msg
from config import load_metadata
from query_engine import HANDLERS


def get_port():
    while True:
        text = input("Enter the port number to listen on: ").strip()
        if text.isdigit() and 1 <= int(text) <= 65535:
            return int(text)
        print("Error: port must be a whole number between 1 and 65535.")


def handle_client(conn, addr, meta):
    print(f"[+] Connected: {addr[0]}:{addr[1]}")
    with conn:
        while True:
            message = recv_msg(conn)
            if message is None:
                break
            print(f"[{addr[0]}] received: {message}")
            qid = match_query(message)
            if qid is None:
                reply = REJECT_MSG
            else:
                try:
                    reply = HANDLERS[qid](meta)
                except Exception as err:                       # keep serving after a DB error
                    reply = f"Server error while processing the query: {err}"
            send_msg(conn, reply)
    print(f"[-] Disconnected: {addr[0]}:{addr[1]}")


def main():
    meta = load_metadata()
    port = get_port()
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind(("0.0.0.0", port))
        except OSError as err:
            print(f"Error: could not bind to port {port}: {err}")
            return
        server.listen()
        print(f"Server (House {meta.local_house}) listening on port {port}. Press Ctrl+C to stop.")
        try:
            while True:
                conn, addr = server.accept()
                threading.Thread(target=handle_client, args=(conn, addr, meta), daemon=True).start()
        except KeyboardInterrupt:
            print("\nServer stopped.")


if __name__ == "__main__":
    main()
