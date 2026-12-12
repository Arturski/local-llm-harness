#!/usr/bin/env python3
"""netcalc - address arithmetic with Python's ipaddress module, so subnets are computed and not guessed. Standard library only.

  netcalc.py info CIDR                  network, mask, first and last host, broadcast, number of usable hosts
  netcalc.py fit HOSTS...               the smallest subnet that holds that many hosts (HOSTS + network + broadcast)
  netcalc.py contains CIDR ADDR...      is each address inside the network: yes or no
  netcalc.py split CIDR PREFIX          cut the network into equal subnets of /PREFIX
  netcalc.py plan CIDR NAME=HOSTS...    one subnet per name, largest first, inside CIDR; exit status 1 if they do not fit
  netcalc.py check PARENT CIDR...       each one a proper network inside PARENT, and no two overlap; exit status 1 if not
  netcalc.py overlap CIDR CIDR...       the pairs that overlap; exit status 1 if there are any
A CIDR with host bits set (10.1.2.3/22) is accepted by info and contains, which say which network it lies in;
check refuses it. Usable hosts = addresses - 2, except /31 (2) and /32 (1).
"""
import ipaddress, sys


def die(msg):
    print("netcalc: " + msg, file=sys.stderr); sys.exit(2)


def net(text, strict=False):
    try: return ipaddress.ip_network(text.strip(), strict=strict)
    except ValueError as e: die("%r is not a network: %s" % (text, e))


def usable(n):
    return n.num_addresses - 2 if n.num_addresses > 2 else n.num_addresses


def prefix_for(hosts, bits=32):
    """The longest prefix whose subnet still has `hosts` usable addresses."""
    for p in range(bits, -1, -1):
        size = 2 ** (bits - p)
        if (size - 2 if size > 2 else size) >= hosts: return p
    die("%d hosts do not fit in any subnet" % hosts)


def line(n, name=""):
    hosts = list(n.hosts()) if n.num_addresses <= 4 else None
    first = hosts[0] if hosts else n.network_address + 1
    last = hosts[-1] if hosts else n.broadcast_address - 1
    return "%s%-18s hosts %s - %s  broadcast %s  usable %d" % (name and "%-14s " % name, n, first, last, n.broadcast_address, usable(n))


def info(args):
    for text in args:
        n = net(text); given = text.split("/")[0]
        print("network    %s" % n)
        if str(n.network_address) != given: print("note       %s is a host address inside %s, not a network address" % (given, n))
        print("netmask    %s   (wildcard %s)" % (n.netmask, n.hostmask))
        print("addresses  %d   usable hosts %d" % (n.num_addresses, usable(n)))
        hosts = list(n.hosts()) if n.num_addresses <= 4 else [n.network_address + 1, n.broadcast_address - 1]
        print("hosts      %s - %s" % (hosts[0], hosts[-1]))
        print("%s  %s" % ("broadcast" if n.version == 4 else "last addr", n.broadcast_address))


def fit(args):
    for a in args:
        if not a.isdigit(): die("HOSTS must be a whole number, got %r" % a)
        p = prefix_for(int(a)); size = 2 ** (32 - p)
        print("%s hosts need /%d  (%d addresses, %d usable)" % (a, p, size, size - 2 if size > 2 else size))


def contains(args):
    if len(args) < 2: die("usage: netcalc.py contains CIDR ADDR...")
    n = net(args[0])
    for a in args[1:]:
        try: ip = ipaddress.ip_address(a.split("/")[0])
        except ValueError as e: die(str(e))
        print("%s in %s (%s - %s): %s" % (ip, n, n.network_address, n.broadcast_address, "yes" if ip in n else "no"))


def split(args):
    if len(args) != 2 or not args[1].lstrip("/").isdigit(): die("usage: netcalc.py split CIDR PREFIX")
    n, p = net(args[0], strict=True), int(args[1].lstrip("/"))
    if not n.prefixlen <= p <= n.max_prefixlen: die("the new prefix must be between /%d and /%d" % (n.prefixlen, n.max_prefixlen))
    subs = list(n.subnets(new_prefix=p))
    for s in subs[:64]: print(line(s))
    print("%d subnets of /%d%s" % (len(subs), p, ", first 64 shown" if len(subs) > 64 else ""))


def plan(args):
    if len(args) < 2: die("usage: netcalc.py plan CIDR NAME=HOSTS...")
    parent, want = net(args[0], strict=True), []
    for a in args[1:]:
        name, _, hosts = a.rpartition("=")
        if not name or not hosts.isdigit(): die("write NAME=HOSTS, got %r" % a)
        want.append((int(hosts), name))
    free, placed = [parent], {}                         # free blocks, kept in address order
    for hosts, name in sorted(want, key=lambda w: -w[0]):   # largest first, so every block starts on its own boundary
        p = prefix_for(hosts, parent.max_prefixlen)
        block = next((f for f in free if f.prefixlen <= p), None)
        if block is None:
            print("DOES NOT FIT: %s (%d hosts, /%d) has no room left in %s" % (name, hosts, p, parent)); return 1
        sub = next(block.subnets(new_prefix=p))
        free.remove(block); free = sorted(free + list(block.address_exclude(sub)) if block != sub else free)
        placed[name] = (sub, hosts)
    for hosts, name in want:
        print(line(placed[name][0], name) + "  (asked %d)" % hosts)
    print("left over: %s" % (", ".join(str(f) for f in free) or "nothing"))
    return 0


def pairs(nets):
    return [(a, b) for i, a in enumerate(nets) for b in nets[i + 1:] if a.overlaps(b)]


def check(args):
    if len(args) < 2: die("usage: netcalc.py check PARENT CIDR...")
    parent, bad, nets = net(args[0], strict=True), 0, []
    for a in args[1:]:
        try: n = ipaddress.ip_network(a, strict=True)
        except ValueError as e:
            print("BAD   %s: %s" % (a, e)); bad += 1; continue
        if not n.subnet_of(parent): print("BAD   %s is not inside %s" % (n, parent)); bad += 1
        else: print("ok    " + line(n))
        nets.append(n)
    for a, b in pairs(nets): print("BAD   %s overlaps %s" % (a, b)); bad += 1
    print("%d subnets checked, %d problems" % (len(args) - 1, bad))
    return 1 if bad else 0


def overlap(args):
    found = pairs([net(a) for a in args])
    for a, b in found: print("%s overlaps %s" % (a, b))
    if not found: print("no overlaps among %d networks" % len(args))
    return 1 if found else 0


def main(argv):
    cmds = {"info": info, "fit": fit, "contains": contains, "split": split, "plan": plan, "check": check, "overlap": overlap}
    if len(argv) < 2 or argv[0] not in cmds: print(__doc__.strip(), file=sys.stderr); return 2
    return cmds[argv[0]](argv[1:]) or 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
