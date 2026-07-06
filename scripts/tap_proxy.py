#!/usr/bin/env python3
"""Raw TCP tap: relay 127.0.0.1:<listen_port> -> 127.0.0.1:<upstream_port>,
logging exact bytes of each direction per-connection under <logdir>.
No HTTP parsing — pure byte relay, so nothing about the request/response
framing (chunked transfer, content-length, streaming NDJSON) is altered.

Usage: python3 tap_proxy.py <listen_port> <upstream_port> <logdir>
"""
import socket
import threading
import sys
import os
import time

LISTEN_PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 11434
UPSTREAM_PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 11435
LOGDIR = sys.argv[3] if len(sys.argv) > 3 else "/tmp/tap-logs"
os.makedirs(LOGDIR, exist_ok=True)

conn_counter = 0
counter_lock = threading.Lock()


def relay(src, dst, logfile):
    try:
        with open(logfile, "wb") as f:
            while True:
                data = src.recv(65536)
                if not data:
                    break
                dst.sendall(data)
                f.write(data)
                f.flush()
    except OSError:
        pass
    finally:
        try:
            dst.shutdown(socket.SHUT_WR)
        except OSError:
            pass


def handle(client_sock, conn_id, tag):
    try:
        upstream = socket.create_connection(("127.0.0.1", UPSTREAM_PORT))
    except OSError as e:
        print(f"conn {conn_id}: upstream connect failed: {e}", flush=True)
        client_sock.close()
        return
    req_log = os.path.join(LOGDIR, f"{tag}.{conn_id:06d}.req.raw")
    resp_log = os.path.join(LOGDIR, f"{tag}.{conn_id:06d}.resp.raw")
    t1 = threading.Thread(target=relay, args=(client_sock, upstream, req_log))
    t2 = threading.Thread(target=relay, args=(upstream, client_sock, resp_log))
    t1.start()
    t2.start()
    t1.join()
    t2.join()
    client_sock.close()
    upstream.close()


def main():
    global conn_counter
    tag = os.environ.get("TAP_TAG", "run")
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", LISTEN_PORT))
    srv.listen(50)
    print(f"tap listening on 127.0.0.1:{LISTEN_PORT} -> 127.0.0.1:{UPSTREAM_PORT}, "
          f"logs in {LOGDIR} tag={tag}", flush=True)
    while True:
        client, addr = srv.accept()
        with counter_lock:
            conn_counter += 1
            cid = conn_counter
        print(f"[{time.strftime('%H:%M:%S')}] conn {cid} from {addr} tag={tag}", flush=True)
        threading.Thread(target=handle, args=(client, cid, tag), daemon=True).start()


if __name__ == "__main__":
    main()
