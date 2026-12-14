#!/usr/bin/env python3
"""A Docker network with no internet, for tests that must be truly offline.

The sandbox goes on an internal network (no route out). A relay container sits on that network and on the normal
one, and passes on only the ports the harness needs on the host: the models (11435), the offline library (8090),
its PDF index (8091) and tracing (3300). The sandbox reaches it as host.docker.internal (an /etc/hosts entry), so nothing else changes.

    python3 bench/agents/offline_net.py up      # prints the env to set: PI_SANDBOX_NETWORK, PI_SANDBOX_HOST_IP
    python3 bench/agents/offline_net.py check   # the internet is unreachable, the models and library are reachable
    python3 bench/agents/offline_net.py down
"""
import subprocess, sys

NET, RELAY, SUBNET, RELAY_IP = "pi-offline", "pi-offline-relay", "10.231.77.0/24", "10.231.77.2"
PORTS = (11435, 8090, 8091, 3300)
IMAGE = "pi-sandbox"
RELAY_CODE = r'''
import socket, threading
def pipe(a, b):
    try:
        while True:
            d = a.recv(65536)
            if not d: break
            b.sendall(d)
    except OSError: pass
    finally:
        for s in (a, b):
            try: s.shutdown(socket.SHUT_RDWR)
            except OSError: pass
def serve(port):
    ls = socket.socket(); ls.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1); ls.bind(("0.0.0.0", port)); ls.listen(64)
    while True:
        c, _ = ls.accept()
        try: u = socket.create_connection(("host.docker.internal", port), timeout=10); u.settimeout(None)
        except OSError: c.close(); continue
        threading.Thread(target=pipe, args=(c, u), daemon=True).start(); threading.Thread(target=pipe, args=(u, c), daemon=True).start()
for p in %r: threading.Thread(target=serve, args=(p,), daemon=True).start()
threading.Event().wait()
''' % (PORTS,)


def sh(*a, check=True):
    return subprocess.run(a, capture_output=True, text=True, check=check)


def up():
    if sh("docker", "network", "inspect", NET, check=False).returncode:
        sh("docker", "network", "create", "--internal", "--subnet", SUBNET, NET)
    if sh("docker", "container", "inspect", RELAY, check=False).returncode:
        sh("docker", "run", "-d", "--rm", "--name", RELAY, "--entrypoint", "python3", IMAGE, "-c", RELAY_CODE)
        sh("docker", "network", "connect", "--ip", RELAY_IP, NET, RELAY)
    return {"PI_SANDBOX_NETWORK": NET, "PI_SANDBOX_HOST_IP": RELAY_IP}


def check():
    probe = ("import urllib.request as u\n"
             "def t(x):\n"
             "  try: u.urlopen(x, timeout=8); return 'reachable'\n"
             "  except Exception as e: return 'unreachable (%s)' % type(e).__name__\n"
             "for x in ['https://en.wikipedia.org/', 'http://1.1.1.1/', 'http://host.docker.internal:11435/v1/models', 'http://host.docker.internal:8090/']: print(x, t(x))")
    r = sh("docker", "run", "--rm", "--network", NET, "--add-host", "host.docker.internal:" + RELAY_IP, "--entrypoint", "python3", IMAGE, "-c", probe, check=False)
    print(r.stdout + r.stderr)
    lines = r.stdout.splitlines()
    ok = all("unreachable" in l for l in lines[:2]) and all(l.endswith("reachable") and "unreachable" not in l for l in lines[2:4])
    return ok and len(lines) == 4


def down():
    sh("docker", "rm", "-f", RELAY, check=False); sh("docker", "network", "rm", NET, check=False)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "up"
    if cmd == "up": print("\n".join("%s=%s" % kv for kv in up().items()))
    elif cmd == "check": sys.exit(0 if check() else 1)
    elif cmd == "down": down()
    else: sys.exit(__doc__)
