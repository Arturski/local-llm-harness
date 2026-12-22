"""Runs in a small container on the sandbox's network, which has no route out. Passes each port on to a Unix socket that
harness-api serves on the host; the sandbox reaches it as host.docker.internal. Usage: relay.py SOCKET_DIR PORT..."""
import socket, sys, threading


def pipe(a, b):
    try:
        while d := a.recv(65536): b.sendall(d)
    except OSError: pass
    for s in (a, b):
        try: s.shutdown(socket.SHUT_RDWR)
        except OSError: pass


def join(a, b):
    t = threading.Thread(target=pipe, args=(a, b), daemon=True); t.start(); pipe(b, a); t.join(); a.close(); b.close()


def forward(listener, connect):
    while True:
        c, _ = listener.accept()
        def one(c=c):
            try: u = connect()
            except OSError: c.close(); return
            join(c, u)
        threading.Thread(target=one, daemon=True).start()


def unix(path):
    s = socket.socket(socket.AF_UNIX); s.connect(path); return s


if __name__ == "__main__":
    folder, ports = sys.argv[1], [int(p) for p in sys.argv[2:]]
    for p in ports:
        ls = socket.create_server(("0.0.0.0", p), backlog=64)
        threading.Thread(target=forward, args=(ls, lambda p=p: unix("%s/%d.sock" % (folder, p))), daemon=True).start()
    threading.Event().wait()
