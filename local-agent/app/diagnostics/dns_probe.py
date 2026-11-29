from __future__ import annotations

import ipaddress
import socket
import time
from datetime import UTC, datetime

import dns.exception
import dns.resolver

from app.models.diagnostics import DiagnosticTestResult


def _extract_queryable_dns_servers(dns_servers: list[str]) -> list[str]:
    """Return zone-free IPv4/IPv6 DNS server addresses suitable for dnspython."""
    valid: list[str] = []
    for raw in dns_servers:
        # Strip Windows IPv6 interface zone index (e.g. fe80::...%12) which dnspython rejects.
        clean = raw.split("%", 1)[0].strip()
        try:
            ip = ipaddress.ip_address(clean)
        except ValueError:
            continue
        if ip.version == 4:
            # Prefer IPv4 resolvers first for reliable local reachability.
            valid.insert(0, clean)
        elif not ip.is_link_local:
            valid.append(clean)
    return valid


def run_dns_probe(
    *,
    domain: str = "example.com",
    dns_servers: list[str] | None = None,
    timeout_seconds: float = 2.5,
    resolver_factory: type[dns.resolver.Resolver] | None = None,
) -> DiagnosticTestResult:
    """Measure DNS lookup latency and status using configured DNS servers or OS fallback."""
    now = datetime.now(UTC)
    queryable_servers = _extract_queryable_dns_servers(dns_servers or [])
    resolver_cls = resolver_factory or dns.resolver.Resolver

    if queryable_servers:
        started = time.perf_counter()
        try:
            resolver = resolver_cls(configure=False)
            resolver.nameservers = queryable_servers[:2]
            resolver.timeout = min(timeout_seconds, 3.0)
            resolver.lifetime = min(timeout_seconds * 1.5, 4.0)
            answers = resolver.resolve(domain, "A")
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            records = [str(rdata) for rdata in answers]
            status = "warn" if elapsed_ms > 120.0 else "pass"
            return DiagnosticTestResult(
                test_name="dns_resolution",
                measured_value=elapsed_ms,
                unit="ms",
                status=status,
                timestamp=now,
                measurement_source="dnspython",
                details={
                    "domain": domain,
                    "nameservers_queried": resolver.nameservers,
                    "resolved_count": len(records),
                },
            )
        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer) as exc:
            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            return DiagnosticTestResult(
                test_name="dns_resolution",
                measured_value=elapsed_ms,
                unit="ms",
                status="fail",
                timestamp=now,
                measurement_source="dnspython",
                details={"domain": domain, "nameservers_queried": queryable_servers[:2]},
                error=f"DNS resolution returned no valid record for '{domain}': {exc}",
            )
        except (dns.exception.Timeout, dns.resolver.NoNameservers, OSError) as exc:
            return DiagnosticTestResult(
                test_name="dns_resolution",
                measured_value=None,
                unit="ms",
                status="fail",
                timestamp=now,
                measurement_source="dnspython",
                details={"domain": domain, "nameservers_queried": queryable_servers[:2]},
                error=f"DNS query failed against configured DNS server(s): {exc}",
            )

    # Fallback to OS resolver via socket.getaddrinfo when no explicit IPv4/non-link-local DNS IP exists.
    started = time.perf_counter()
    try:
        infos = socket.getaddrinfo(domain, None, type=socket.SOCK_STREAM)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        status = "warn" if elapsed_ms > 120.0 else "pass"
        return DiagnosticTestResult(
            test_name="dns_resolution",
            measured_value=elapsed_ms,
            unit="ms",
            status=status,
            timestamp=now,
            measurement_source="socket_getaddrinfo",
            details={
                "domain": domain,
                "nameservers_queried": ["os_default_resolver"],
                "resolved_count": len(infos),
            },
        )
    except OSError as exc:
        return DiagnosticTestResult(
            test_name="dns_resolution",
            measured_value=None,
            unit="ms",
            status="fail",
            timestamp=now,
            measurement_source="socket_getaddrinfo",
            details={"domain": domain, "nameservers_queried": ["os_default_resolver"]},
            error=f"OS DNS resolution failed for '{domain}': {exc}",
        )
