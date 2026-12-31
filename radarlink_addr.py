#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""The addresses of this PC for viewers (best first), their QR code, and the redirect from http:// to https://."""
import re, socket, subprocess, sys

import cv2
import numpy as np

REDIRECT_WAIT_S = 15


def default_ip():
    """The address this PC uses to reach other networks ('' when there is none)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))                       # UDP: nothing is sent
        return s.getsockname()[0]
    except OSError:
        return ""
    finally:
        s.close()


def rank(ip, main=""):
    """Order of the addresses: the main one, other networks, then the PC's own virtual networks."""
    if ip == main:
        return 0
    virtual = ip.startswith("192.168.137.") or re.fullmatch(r"172\.(1[6-9]|2\d|3[01])\.\d+\.1", ip) is not None
    return 2 if virtual else 1


def ipv4(found=None, main=None):
    """IPv4 addresses viewers may use, the best first. Addresses without a network (169.254...) are left out."""
    if main is None:
        main = default_ip()
    if found is None:
        try:
            found = socket.gethostbyname_ex(socket.gethostname())[2]
        except OSError:
            found = []
    ips = {ip for ip in list(found) + [main] if ip and not ip.startswith(("127.", "169.254.", "0."))}
    return sorted(ips, key=lambda ip: (rank(ip, main), [int(x) for x in ip.split(".")])) or ["127.0.0.1"]


def public_ipv6():
    """Global IPv6 addresses usable by remote viewers (skips Windows' daily-changing
    'Temporary' privacy addresses, link-local fe80:: and private fd00::/8)."""
    ips = []
    if sys.platform.startswith("win"):
        try:
            out = subprocess.run(["netsh", "interface", "ipv6", "show", "addresses"],
                                 capture_output=True, text=True, timeout=5,
                                 creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 5 and parts[0] in ("Dhcp", "Public") and parts[1] == "Preferred":
                    ip = parts[-1].split("%")[0]
                    if ip[:1] in ("2", "3") and ip not in ips:
                        ips.append((0 if parts[0] == "Dhcp" else 1, ip))  # Dhcp = most stable
            ips = [ip for _, ip in sorted(ips)]
        except (OSError, subprocess.SubprocessError):
            pass
    if not ips:
        try:
            for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET6):
                ip = info[4][0].split("%")[0]
                if ip[:1] in ("2", "3") and ip not in ips:
                    ips.append(ip)
        except OSError:
            pass
    return ips


def find():
    """(IPv4 addresses, public IPv6 addresses) of this PC now."""
    return ipv4(), public_ipv6()


def urls(addr, host, port, https):
    """Links for viewers, the best first. host: the listen address of the settings."""
    sc = "https" if https else "http"
    hosts = list(addr[0]) + list(addr[1]) if host in ("0.0.0.0", "::", "") else [host.strip("[]")]
    return [f"{sc}://[{h}]:{port}" if ":" in h else f"{sc}://{h}:{port}" for h in hosts]


def qr(text, size=240):
    """QR code as a black and white picture (about size x size) with the white edge scanners need."""
    q = cv2.QRCodeEncoder.create().encode(text)
    dark = np.where(q < 128)                             # the encoder's own edge differs between versions: cut it off
    q = q[dark[0].min():dark[0].max() + 1, dark[1].min():dark[1].max() + 1]
    q = cv2.copyMakeBorder(q, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=255)
    k = max(1, round(size / q.shape[0]))
    return cv2.resize(q, None, fx=k, fy=k, interpolation=cv2.INTER_NEAREST)


def plain_answer(head):
    """Answer to a plain http:// request on the https port: pages are sent on to https://, anything else is refused.
    302 and not 301: browsers would remember 301 even after HTTPS has been turned off."""
    text = head.decode("latin-1")
    m = re.match(r"(GET|HEAD) (/[^\s]*) HTTP/1\.[01]\r\n", text)
    host = re.search(r"\r\nhost:[ \t]*([A-Za-z0-9.\-]+(?::\d{1,5})?|\[[0-9A-Fa-f:.]+\](?::\d{1,5})?)[ \t]*\r\n", text, re.I)
    if m and host and not re.match(r"/(api|oe|rec|stream|live|box)\b", m[2]):
        return (f"HTTP/1.1 302 Found\r\nLocation: https://{host[1]}{m[2]}\r\nContent-Length: 0\r\n"
                "Cache-Control: no-store\r\nConnection: close\r\n\r\n").encode("latin-1")
    body = b"This site uses HTTPS. Open the address with https:// in front."
    return (f"HTTP/1.1 400 Bad Request\r\nContent-Type: text/plain\r\nContent-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n").encode("latin-1") + body


def secure_socket(ctx, sock):
    """A new connection on the https port -> the encrypted socket, or None after answering a plain http:// request."""
    sock.settimeout(REDIRECT_WAIT_S)
    first = sock.recv(1, socket.MSG_PEEK)
    if not first:
        return None
    if first == b"\x16":                                 # the start of every TLS connection
        return ctx.wrap_socket(sock, server_side=True, do_handshake_on_connect=False)
    if first in b"GHPDOC":                               # GET, HEAD, POST, PUT, DELETE, OPTIONS, CONNECT
        head = b""
        while b"\r\n\r\n" not in head and len(head) < 16384:
            part = sock.recv(4096)
            if not part:
                return None
            head += part
        sock.sendall(plain_answer(head))
    return None
