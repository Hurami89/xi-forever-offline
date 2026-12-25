"""(2026-12-20, the user: "Can you also write the ipv6 support") Worlds reached over IPv6.

The game (FFXI's client, xiloader) only speaks IPv4: the server sends it the address of each zone as four numbers. A
world whose home internet only takes incoming connections over IPv6 (Starlink and other shared-address internet, where
IPv4 is shared with other customers) is still reachable through a bridge at each end:

  the visitor's PC   game -> 127.88.66.1 (GAME_ADDRESS)  --- this bridge ---> [the world's IPv6 address]
  the world          [::] ----------------------------------- this bridge ---> 127.0.0.1 (the game servers)

The world's zone address (zone_settings.zoneip) is GAME_ADDRESS, so every zone change sends the game back to the
visitor's own bridge, which passes it on over IPv6. Both ends use the same game ports (GAME_TCP_PORTS, GAME_UDP_PORTS)
and the launcher's co-op door is reached over IPv6 directly (Python speaks it), so it is only bridged at the world.

At the world, each visitor's network (its /64) comes in from its own loopback address 127.66.x.y, so the game servers
and the co-op door still tell households apart (the per-address limits and bans keep working).

Standard library only. Used by launcher_coop.game_bridge (visits) and, at a world, run as a program:
    python launcher_bridge6.py world [--to 127.0.0.1] [--tcp 54230,...] [--udp 54230] [--door 54100]
"""
import hashlib
import ipaddress
import selectors
import socket
import sys
import threading
import time

GAME_ADDRESS = "127.88.66.1"          # where a visitor's game finds a world reached over IPv6 (its PC's own loopback)
GAME_TCP_PORTS = (54230, 54231, 54001, 54002, 51220, 51240)
GAME_UDP_PORTS = (54230,)
UDP_IDLE = 300                        # a game that sent nothing for this long has gone (the game sends every second)
NO_ANSWER = 10                        # (2026-12-20) seconds of game packets with nothing back: said once, with where it stops
CONNECT_TIMEOUT = 10


def is_ipv6(address):
    """An IPv6 address written out (no zone such as %eth0, no brackets)."""
    text = str(address or "").strip()
    if "%" in text or ":" not in text:
        return False
    try:
        ipaddress.IPv6Address(text)
        return True
    except ValueError:
        return False


def household_source(address):
    """The loopback address a visitor's network comes in from at the world: 127.66.x.y from its /64 (its home)."""
    try:
        ip = ipaddress.ip_address(str(address).split("%")[0])
    except ValueError:
        return None
    if ip.version == 6 and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    key = (ip.packed[:8] if ip.version == 6 else ip.packed)
    digest = hashlib.sha256(b"xifo-household:" + key).digest()
    return "127.66.%d.%d" % (digest[0], 1 + digest[1] % 254)


def _listen_socket(kind, host, port):
    family = socket.AF_INET6 if ":" in host else socket.AF_INET
    sock = socket.socket(family, kind)
    if family == socket.AF_INET6:
        sock.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)      # the game servers keep IPv4 for themselves
    if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):                             # Windows: never share a port with another program
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    else:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((host, port))
    if kind == socket.SOCK_STREAM:
        sock.listen(64)
        sock.settimeout(1.0)          # the accept loop looks at "running" every second (a blocked accept holds the port)
    elif hasattr(socket, "SIO_UDP_CONNRESET"):                              # Windows: a gone game is no error for the rest
        try:
            sock.ioctl(socket.SIO_UDP_CONNRESET, False)
        except (OSError, ValueError):
            pass
    return sock


def _answer_from_same_address(listener, host):
    """(2026-12-20, the user's phone: the game's world packets came in, the answers never reached the game) A socket
    listening on every address answers UDP from whichever address the system prefers: on a phone that is its
    "temporary" IPv6 address, not the one the game sent to, and the game (and routers) drop such answers. Asks the
    system which address each packet came in on, to answer from it. (level, type) for recvmsg / sendmsg, or None."""
    if not hasattr(socket.socket, "recvmsg"):        # (Windows has none; its bridge listens on one address anyway)
        return None
    try:
        if host == "::" and hasattr(socket, "IPV6_RECVPKTINFO") and hasattr(socket, "IPV6_PKTINFO"):
            listener.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_RECVPKTINFO, 1)
            return socket.IPPROTO_IPV6, socket.IPV6_PKTINFO
        if host == "0.0.0.0" and hasattr(socket, "IP_PKTINFO"):
            listener.setsockopt(socket.IPPROTO_IP, socket.IP_PKTINFO, 1)
            return socket.IPPROTO_IP, socket.IP_PKTINFO
    except OSError:
        pass
    return None


def _target(host, port, kind):
    info = socket.getaddrinfo(host, port, 0, kind)
    if not info:
        raise OSError(f"no address for {host}")
    return info[0][0], info[0][4]


class Bridge:
    """Passes the game's ports from listen_host to target_host (TCP and UDP), until stop().
    source(client_address) -> the local address to come from at the target, or None for any."""

    def __init__(self, listen_host, target_host, tcp_ports=GAME_TCP_PORTS, udp_ports=GAME_UDP_PORTS, source=None,
                 log=None, verbose=False):
        self.listen_host, self.target_host = listen_host, target_host
        self.tcp_ports, self.udp_ports = tuple(tcp_ports), tuple(udp_ports)
        self.source = source
        self.log = log or (lambda text: None)
        self.sockets, self.threads = [], []
        self.answer_info = {}         # UDP socket -> (level, type) for answering from the address used (see below)
        self.running = False
        self.failures = {}            # port -> the last time a connection to the world failed (said once a minute)
        self.seen = {}                # (2026-12-20) (kind, port, who) -> when it was last said that a game came in
        self.verbose = verbose        # say each game that comes in (the world's log); "no answer" is always said

    # --- starting and stopping ---
    def start(self):
        """Opens every port first, so a port another program holds is reported before anything runs (OSError, with the
        port in its text)."""
        opened = []
        try:
            for port in self.tcp_ports:
                opened.append(("tcp", port, self._open(socket.SOCK_STREAM, port)))
            for port in self.udp_ports:
                opened.append(("udp", port, self._open(socket.SOCK_DGRAM, port)))
        except OSError:
            for _kind, _port, sock in opened:
                sock.close()
            raise
        self.running = True
        for kind, port, sock in opened:
            self.sockets.append(sock)
            work = self._accept_loop if kind == "tcp" else self._udp_loop
            thread = threading.Thread(target=work, args=(sock, port), daemon=True, name=f"bridge6-{kind}{port}")
            thread.start()
            self.threads.append(thread)
        return self

    def _open(self, kind, port):
        try:
            sock = _listen_socket(kind, self.listen_host, port)
            if kind == socket.SOCK_DGRAM:            # (before the first packet can come in)
                self.answer_info[sock] = _answer_from_same_address(sock, self.listen_host)
            return sock
        except OSError as e:
            what = "TCP" if kind == socket.SOCK_STREAM else "UDP"
            raise OSError(e.errno, f"{self.listen_host} {what} {port}: {e.strerror or e}") from e

    def stop(self):
        self.running = False
        for thread in self.threads:              # each loop sees "running" within a second and lets its port go
            thread.join(timeout=3)
        for sock in self.sockets:
            try:
                sock.close()
            except OSError:
                pass
        self.sockets = []
        self.threads = []

    def __enter__(self):
        return self.start()

    def __exit__(self, *exc):
        self.stop()

    def _failed(self, port, error):
        now = time.time()
        if now - self.failures.get(port, 0) > 60:
            self.failures[port] = now
            self.log(f"IPv6 bridge: could not reach {self.target_host} port {port} ({error}).")

    def _came(self, kind, port, who):
        """Says (once every 10 minutes per game and port) that a game's connection came in: where a world stops answering
        is then plain in the log (the game got this far)."""
        if not self.verbose:
            return
        key = (kind, port, household_source(who) or who)
        now = time.time()
        if now - self.seen.get(key, 0) > 600:
            self.seen[key] = now
            self.log(f"IPv6 bridge: {kind} {port} from {who} -> {self.target_host}")

    def _upstream(self, kind, port, client):
        family, where = _target(self.target_host, port, kind)
        sock = socket.socket(family, kind)
        try:
            src = self.source(client) if self.source else None
            if src:
                sock.bind((src, 0))
            if kind == socket.SOCK_STREAM:
                sock.settimeout(CONNECT_TIMEOUT)
                sock.connect(where)
                sock.settimeout(None)
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            else:
                sock.connect(where)
            return sock
        except OSError:
            sock.close()
            raise

    # --- TCP ---
    def _accept_loop(self, listener, port):
        while self.running:
            try:
                client, address = listener.accept()
                client.settimeout(None)
            except socket.timeout:
                continue
            except OSError:
                if not self.running:
                    return
                time.sleep(0.2)
                continue
            threading.Thread(target=self._tcp_pair, args=(client, address, port), daemon=True).start()

    def _tcp_pair(self, client, address, port):
        self._came("TCP", port, address[0])
        try:
            client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            remote = self._upstream(socket.SOCK_STREAM, port, address[0])
        except OSError as e:
            self._failed(port, e)
            client.close()
            return
        left, lock = [2], threading.Lock()

        def pump(a, b):
            try:
                while True:
                    data = a.recv(65536)
                    if not data:
                        break
                    b.sendall(data)
            except OSError:
                pass
            try:
                b.shutdown(socket.SHUT_WR)
            except OSError:
                pass
            with lock:
                left[0] -= 1
                finished = left[0] == 0
            if finished:                       # both ways are finished
                a.close()
                b.close()

        threading.Thread(target=pump, args=(remote, client), daemon=True).start()
        pump(client, remote)

    # --- UDP (the game world itself) ---
    def _udp_loop(self, listener, port):
        """One loop per UDP port: each game (client address) gets its own socket toward the world, so the world answers
        each game separately; answers go back to the game from the listening socket."""
        picker = selectors.DefaultSelector()
        picker.register(listener, selectors.EVENT_READ, None)
        flows = {}                  # client address -> [socket, last time, sent, answers, since]
        info = self.answer_info.get(listener)
        local = {}                  # client address -> the address it sent to (answers go out from it), with info
        last_sweep = time.time()
        try:
            while self.running:
                try:
                    events = picker.select(timeout=1)
                except (OSError, ValueError):
                    return
                for key, _mask in events:
                    if key.data is None:
                        try:
                            if info:
                                data, extra, _flags, client = listener.recvmsg(65535, socket.CMSG_SPACE(64))
                                for level, kind, value in extra:
                                    if (level, kind) == info:
                                        local[client] = value
                            else:
                                data, client = listener.recvfrom(65535)
                        except OSError:
                            if not self.running:
                                return
                            continue
                        flow = flows.get(client)
                        if flow is None:
                            try:
                                up = self._upstream(socket.SOCK_DGRAM, port, client[0])
                            except OSError as e:
                                self._failed(port, e)
                                continue
                            up.setblocking(False)
                            flow = flows[client] = [up, time.time(), 0, 0, time.time()]   # sent, answers, since
                            picker.register(up, selectors.EVENT_READ, client)
                            self._came("UDP", port, client[0])
                        flow[1] = time.time()
                        flow[2] += 1
                        try:
                            flow[0].send(data)
                        except OSError as e:
                            self._failed(port, e)
                    else:
                        client = key.data
                        flow = flows.get(client)
                        if flow is None:
                            continue
                        try:
                            while True:
                                data = flow[0].recv(65535)
                                if client in local:
                                    listener.sendmsg([data], [(info[0], info[1], local[client])], 0, client)
                                else:
                                    listener.sendto(data, client)
                                flow[1] = time.time()
                                flow[3] += 1
                        except (BlockingIOError, InterruptedError):
                            pass
                        except OSError:          # (the world said the port is closed: drop this game's way through)
                            pass
                now = time.time()
                for client, flow in flows.items():    # (2026-12-20) a game that gets nothing back: where it stops
                    if flow[3] == 0 and flow[2] and now - flow[4] > NO_ANSWER and len(flow) == 5:
                        flow.append(True)
                        self.log(f"IPv6 bridge: no answer on UDP {port} from {self.target_host} after {flow[2]} packets "
                                 f"from the game at {client[0]} (the game world's connection stops there).")
                if now - last_sweep > 30:
                    last_sweep = now
                    for client in [c for c, f in flows.items() if now - f[1] > UDP_IDLE]:
                        up = flows.pop(client)[0]
                        local.pop(client, None)
                        picker.unregister(up)
                        up.close()
        finally:
            for flow in flows.values():
                flow[0].close()
            picker.close()


def visit_bridge(world_address, log=None):
    """A visitor's PC: the game's ports on GAME_ADDRESS passed to the world's IPv6 address. Started (OSError when a
    port is taken or the address cannot be used: on a Mac, 127.88.66.1 first needs: sudo ifconfig lo0 alias 127.88.66.1)."""
    return Bridge(GAME_ADDRESS, world_address, log=log).start()


def world_bridge(target="127.0.0.1", tcp_ports=GAME_TCP_PORTS, udp_ports=GAME_UDP_PORTS, door=None, log=None):
    """A world: IPv6 visitors on every address of this machine ([::]) passed to its game servers, each household from
    its own loopback address. door: the launcher's co-op door (TCP) too."""
    tcp = tuple(tcp_ports) + ((int(door),) if door else ())
    return Bridge("::", target, tcp, udp_ports, source=household_source, log=log, verbose=True).start()


def main(argv):
    """python launcher_bridge6.py world [--to 127.0.0.1] [--tcp 54230,54231,...] [--udp 54230] [--door 54100]
    Runs until stopped (Ctrl+C or a signal)."""
    if len(argv) < 2 or argv[1] != "world":
        print(main.__doc__)
        return 2
    opts = {"--to": "127.0.0.1", "--tcp": ",".join(map(str, GAME_TCP_PORTS)), "--udp": ",".join(map(str, GAME_UDP_PORTS)),
            "--door": ""}
    rest = argv[2:]
    while rest:
        if rest[0] not in opts or len(rest) < 2:
            print(main.__doc__)
            return 2
        opts[rest[0]], rest = rest[1], rest[2:]
    ports = lambda text: tuple(int(p) for p in text.split(",") if p.strip())
    log = lambda text: print(time.strftime("%Y-%m-%d %H:%M:%S ") + text, flush=True)
    try:
        bridge = world_bridge(opts["--to"], ports(opts["--tcp"]), ports(opts["--udp"]), opts["--door"] or None, log=log)
    except OSError as e:
        log(f"IPv6 bridge: could not open {e.strerror or e}")
        return 1
    log("IPv6 bridge: open on [::] TCP %s, UDP %s -> %s" % (",".join(map(str, bridge.tcp_ports)),
                                                          ",".join(map(str, bridge.udp_ports)), opts["--to"]))
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        bridge.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
