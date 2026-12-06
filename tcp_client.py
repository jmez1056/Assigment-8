"""tcp_client.py - TCP client for the distributed IoT system (CECS 327, Assignment 8).

Accepts only the three supported queries; anything else is rejected locally with a
friendly message. Valid queries are sent to the server and the final result is shown.
"""
import socket

from common import QUERIES, REJECT_MSG, match_query, recv_msg, send_msg


def valid_ip(text):
    try:
        socket.inet_aton(text)
        return text.count(".") == 3
    except OSError:
        return False


def valid_port(text):
    return text.isdigit() and 1 <= int(text) <= 65535


def main():
    ip = input("Enter server IP address: ").strip()
    if not valid_ip(ip):
        print(f"Error: '{ip}' is not a valid IP address.")
        return
    port_text = input("Enter server port number: ").strip()
    if not valid_port(port_text):
        print(f"Error: '{port_text}' is not a valid port (1-65535).")
        return
    port = int(port_text)

    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(10)
            sock.connect((ip, port))
            sock.settimeout(120)                      # queries touching two databases can take a while
            print(f"Connected to {ip}:{port}. Type 'quit' to exit.\nSupported queries:")
            for n, q in QUERIES.items():
                print(f"  {n}. {q}")
            while True:
                message = input("\nQuery: ").strip()
                if message.lower() == "quit":
                    break
                if not message:
                    continue
                if match_query(message) is None:      # reject before touching the network
                    print(REJECT_MSG)
                    continue
                send_msg(sock, message)
                reply = recv_msg(sock)
                if reply is None:
                    print("Server closed the connection.")
                    break
                print("\n" + reply)
    except socket.timeout:
        print(f"Error: connection to {ip}:{port} timed out. Check the IP, port forwarding, and firewall.")
    except ConnectionRefusedError:
        print(f"Error: connection refused at {ip}:{port}. Is the server running?")
    except OSError as err:
        print(f"Error: could not communicate with {ip}:{port}: {err}")
    print("Client closed.")


if __name__ == "__main__":
    main()
