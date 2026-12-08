"""Generate WireGuard and OpenVPN gateway and client profiles."""

import base64
import ipaddress
import secrets
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, x25519
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

PORTS = {"wireguard": 51820, "openvpn": 1194}
NETWORKS = {
    kind: ipaddress.IPv4Network(f"10.77.{number}.0/24")
    for kind, number in (("wireguard", 42), ("openvpn", 43))
}
MTU = 1280


def wireguard_keys():
    key = x25519.X25519PrivateKey.generate()
    private = key.private_bytes(
        serialization.Encoding.Raw,
        serialization.PrivateFormat.Raw,
        serialization.NoEncryption(),
    )
    public = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    )
    return tuple(base64.b64encode(value).decode() for value in (private, public))


def pem_key(key):
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()


def certificate(key, name, *, issuer=None, signing_key=None, usage=None):
    subject = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name)])
    now = datetime.now(timezone.utc)
    ca = issuer is None
    builder = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject if ca else issuer.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=3650 if ca else 365))
        .add_extension(
            x509.BasicConstraints(ca=ca, path_length=0 if ca else None), critical=True
        )
        .add_extension(
            x509.KeyUsage(
                digital_signature=not ca,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=ca,
                crl_sign=ca,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
    )
    if usage:
        builder = builder.add_extension(x509.ExtendedKeyUsage([usage]), critical=False)
    return (
        builder.sign(signing_key or key, hashes.SHA256())
        .public_bytes(serialization.Encoding.PEM)
        .decode()
    )


def gateway_config(kind, directory, gateway, clients):
    if kind == "wireguard":
        peers = [
            "[Peer]\nPublicKey = "
            + row["public"]
            + f"\nAllowedIPs = {NETWORKS[kind][row['slot']]}/32"
            for row in clients.values()
            if row["protocol"] == kind
        ]
        header = f"[Interface]\nPrivateKey = {gateway['wg_private']}\nAddress = {NETWORKS[kind][1]}/24\nListenPort = {PORTS[kind]}\nMTU = {MTU}"
        return "paqetwg.conf", "\n\n".join([header, *peers]) + "\n"
    return (
        "openvpn.conf",
        f"""local 127.0.0.1
port {PORTS[kind]}
proto udp4
dev paovpn0
dev-type tun
topology subnet
server {NETWORKS[kind].network_address} {NETWORKS[kind].netmask}
ca {directory}/ca.crt
cert {directory}/server.crt
key {directory}/server.key
tls-crypt {directory}/tls-crypt.key
dh none
tls-version-min 1.2
remote-cert-tls client
data-ciphers AES-128-GCM:AES-256-GCM:CHACHA20-POLY1305
allow-compression no
client-config-dir {directory}/ccd
ccd-exclusive
tun-mtu {MTU}
mssfix 1250
keepalive 10 60
persist-key
persist-tun
explicit-exit-notify 1
status {directory}/openvpn-status.csv 10
status-version 3
verb 3
""",
    )


def ensure_openvpn_keys(gateway):
    if gateway.get("ca_key"):
        return
    ca_key, server_key = (ec.generate_private_key(ec.SECP256R1()) for _ in range(2))
    ca = certificate(ca_key, "Paqet Gaming CA")
    server_cert = certificate(
        server_key,
        "paqet-gaming",
        issuer=x509.load_pem_x509_certificate(ca.encode()),
        signing_key=ca_key,
        usage=ExtendedKeyUsageOID.SERVER_AUTH,
    )
    gateway.update(
        ca_key=pem_key(ca_key),
        ca=ca,
        server_key=pem_key(server_key),
        server_cert=server_cert,
        tls_crypt="-----BEGIN OpenVPN Static key V1-----\n"
        + "\n".join(secrets.token_hex(16) for _ in range(16))
        + "\n-----END OpenVPN Static key V1-----\n",
    )


def client_profile(kind, gateway, endpoint, port, dns, routes, slot, key):
    ip = NETWORKS[kind][slot]
    test = str(NETWORKS[kind][1])
    if kind == "wireguard":
        secret, public = wireguard_keys()
        allowed = (
            routes if routes == ["0.0.0.0/0"] else [*routes, test + "/32", dns + "/32"]
        )
        text = (
            f"[Interface]\nPrivateKey = {secret}\nAddress = {ip}/32\nDNS = {dns}\nMTU = {MTU}\n\n"
            f"[Peer]\nPublicKey = {gateway['wg_public']}\nEndpoint = {endpoint}:{port}\n"
            f"AllowedIPs = {', '.join(allowed)}\nPersistentKeepalive = 25\n"
        )
        return public, text, "conf"
    private = ec.generate_private_key(ec.SECP256R1())
    ca_key = serialization.load_pem_private_key(
        gateway["ca_key"].encode(), password=None
    )
    cert = certificate(
        private,
        key,
        issuer=x509.load_pem_x509_certificate(gateway["ca"].encode()),
        signing_key=ca_key,
        usage=ExtendedKeyUsageOID.CLIENT_AUTH,
    )
    lines = [
        "client",
        "dev tun",
        "proto udp4",
        f"remote {endpoint} {port}",
        "nobind",
        "persist-key",
        "persist-tun",
        "remote-cert-tls server",
        "verify-x509-name paqet-gaming name",
        "tls-version-min 1.2",
        "data-ciphers AES-128-GCM:AES-256-GCM:CHACHA20-POLY1305",
        "allow-compression no",
        f"tun-mtu {MTU}",
        "mssfix 1250",
        f"dhcp-option DNS {dns}",
    ]
    if routes == ["0.0.0.0/0"]:
        lines.append("redirect-gateway def1")
    else:
        for route in [*routes, dns + "/32"]:
            network = ipaddress.IPv4Network(route)
            lines.append(f"route {network.network_address} {network.netmask}")
    for tag, value in (
        ("ca", gateway["ca"]),
        ("cert", cert),
        ("key", pem_key(private)),
        ("tls-crypt", gateway["tls_crypt"]),
    ):
        lines.append(f"<{tag}>\n{value}</{tag}>")
    return "", "\n".join(lines) + "\n", "ovpn"
