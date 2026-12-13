#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""HTTPS for RadarLink: a self-signed certificate made on the radar PC, or the site's own.

Browsers warn once about a self-signed certificate ("Not secure / Advanced / Proceed"); after that
the connection is encrypted. Programs (OceanEye) can check the certificate by its SHA-256
fingerprint, shown in the RadarLink window.
"""
import datetime, ipaddress, os, socket, ssl

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
    HAVE_CRYPTO = True
except ImportError:
    HAVE_CRYPTO = False


def make_self_signed(cert_path, key_path, names=(), ips=(), days=3650, cn="RadarLink"):
    """Create a key and a self-signed certificate valid for the given host names and addresses."""
    if not HAVE_CRYPTO:
        raise RuntimeError("Creating a certificate needs the 'cryptography' package "
                           "(python -m pip install cryptography)")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    sans = [x509.DNSName(n) for n in dict.fromkeys(["localhost", socket.gethostname(), *names]) if n]
    for ip in dict.fromkeys(["127.0.0.1", "::1", *ips]):
        try:
            sans.append(x509.IPAddress(ipaddress.ip_address(ip.split("%")[0])))
        except ValueError:
            pass
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn),
                         x509.NameAttribute(NameOID.ORGANIZATION_NAME, "RadarLink")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(subject).issuer_name(subject)
            .public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(minutes=5)).not_valid_after(now + datetime.timedelta(days=days))
            .add_extension(x509.SubjectAlternativeName(sans), critical=False)
            .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
            .add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(key, hashes.SHA256()))
    os.makedirs(os.path.dirname(os.path.abspath(cert_path)), exist_ok=True)
    with open(key_path, "wb") as f:
        f.write(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.TraditionalOpenSSL,
                                  serialization.NoEncryption()))
    with open(cert_path, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    return cert_info(cert_path)


def cert_info(cert_path):
    """{'subject', 'expires', 'names', 'fingerprint'} of a PEM certificate, or None."""
    try:
        with open(cert_path, "rb") as f:
            pem = f.read()
    except OSError:
        return None
    der = ssl.PEM_cert_to_DER_cert(pem.decode("ascii", "replace"))
    import hashlib
    fp = hashlib.sha256(der).hexdigest().upper()
    info = {"fingerprint": ":".join(fp[i:i + 2] for i in range(0, len(fp), 2)), "subject": "", "expires": "", "names": []}
    if HAVE_CRYPTO:
        c = x509.load_pem_x509_certificate(pem)
        info["subject"] = c.subject.rfc4514_string()
        info["expires"] = c.not_valid_after_utc.strftime("%Y-%m-%d")
        try:
            san = c.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
            info["names"] = [str(v) for v in san.get_values_for_type(x509.DNSName)] + \
                            [str(v) for v in san.get_values_for_type(x509.IPAddress)]
        except x509.ExtensionNotFound:
            pass
    return info


def server_context(cert_path, key_path):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(cert_path, key_path)
    return ctx


def local_addresses():
    """This PC's IP addresses (put in the certificate so browsers accept it for each of them)."""
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None):
            ips.add(info[4][0].split("%")[0])
    except OSError:
        pass
    return sorted(ips)
