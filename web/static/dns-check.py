"""Client-side Gaming DNS acceptance test. Python 3 + dnspython."""
import argparse
import http.client
import json
import secrets
import socket
import ssl
import statistics
import time

import dns.message
import dns.query
import dns.rcode
import dns.rdatatype


def probe(address, host, path, echo_port):
    result = {"ingress": address, "host": host}
    stage = "dns"
    try:
        times = []
        for _ in range(3):
            start = time.monotonic()
            query = dns.message.make_query(host, "A")
            reply = dns.query.udp(query, address, timeout=3)
            times.append(round((time.monotonic() - start) * 1000, 1))
            if reply.rcode() != dns.rcode.NOERROR:
                raise ValueError(dns.rcode.to_text(reply.rcode()))
        ips = [item.address for rrset in reply.answer if rrset.rdtype == dns.rdatatype.A for item in rrset]
        result.update(dns_median_ms=statistics.median(times), answers=ips, ingress_rewrite=address in ips)
        if not ips:
            raise ValueError("no IPv4 answer")
        stage = "tcp"
        start = time.monotonic()
        with socket.create_connection((ips[0], 443), timeout=5) as raw:
            result["tcp_ms"] = round((time.monotonic() - start) * 1000, 1)
            stage = "tls"
            with ssl.create_default_context().wrap_socket(raw, server_hostname=host) as sock:
                result["tls"] = sock.version()
                stage = "http"
                method = "GET" if path else "HEAD"
                sock.sendall(f"{method} {path or '/'} HTTP/1.1\r\nHost: {host}\r\nRange: bytes=0-1048575\r\nConnection: close\r\n\r\n".encode("ascii"))
                response = http.client.HTTPResponse(sock, method=method)
                response.begin()
                result["http"] = response.status
                if path and response.status in (200, 206):
                    start = time.monotonic()
                    data = response.read(1048576)
                    result.update(download_bytes=len(data), sample_mbps=round(8 * len(data) / max(.001, time.monotonic() - start) / 1e6, 2))
    except Exception as error:
        result.update(failed_stage=stage, error=str(error))
    if echo_port:
        samples = []
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(1)
            sock.connect((address, echo_port))
            for _ in range(10):
                tag = secrets.token_bytes(16)
                start = time.monotonic()
                try:
                    sock.send(tag)
                    if sock.recv(256) == tag:
                        samples.append(round((time.monotonic() - start) * 1000, 1))
                except OSError:
                    pass
        result.update(udp_echo_loss_percent=10 * (10 - len(samples)), udp_echo_median_ms=statistics.median(samples) if samples else None)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host")
    parser.add_argument("ingress", nargs="+")
    parser.add_argument("--download-path", help="Path to a known downloadable file on the same host")
    parser.add_argument("--echo-port", type=int, help="UDP route to an operator-controlled echo service")
    args = parser.parse_args()
    if any(ord(c) < 33 or ord(c) > 126 for c in args.host + (args.download_path or "")) or args.download_path and not args.download_path.startswith("/"):
        parser.error("invalid hostname or HTTP path")
    print(json.dumps([probe(ip, args.host, args.download_path, args.echo_port) for ip in args.ingress], indent=2))
