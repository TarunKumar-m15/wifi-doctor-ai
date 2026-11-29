from __future__ import annotations

import ipaddress
import locale
import re
import subprocess
from dataclasses import dataclass
from typing import Literal

AllowlistedCommandId = Literal["netsh_interfaces", "ipconfig_all", "ping", "iperf3"]

_HOSTNAME_PATTERN = re.compile(
    r"^(?=.{1,253}$)(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)*"
    r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$"
)


@dataclass(frozen=True, slots=True)
class CommandExecutionResult:
    """Safe wrapper around read-only OS subprocess output."""

    command_id: AllowlistedCommandId
    returncode: int | None
    stdout: str
    stderr: str
    timed_out: bool = False
    error: str | None = None

    @property
    def ok(self) -> bool:
        return not self.timed_out and self.error is None and self.returncode == 0


def decode_windows_bytes(raw: bytes) -> str:
    """Decode Windows command output safely without crashing on non-ASCII SSIDs."""
    if not raw:
        return ""
    for encoding in ("utf-8", locale.getpreferredencoding(False), "cp1252"):
        if not encoding:
            continue
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def validate_probe_target(target: str) -> str:
    """Validate that a ping target is a plain IP address or safe RFC-compliant hostname."""
    cleaned = target.strip()
    if not cleaned:
        raise ValueError("Probe target cannot be empty.")

    # Strip IPv6 zone index only for validation while rejecting spaces or shell metacharacters.
    if any(ch.isspace() or ch in ";&|`$><\\'\"" for ch in cleaned):
        raise ValueError("Probe target contains disallowed characters.")

    candidate_ip = cleaned.split("%", 1)[0]
    try:
        ipaddress.ip_address(candidate_ip)
        return cleaned
    except ValueError:
        pass

    if _HOSTNAME_PATTERN.match(cleaned):
        return cleaned

    raise ValueError(f"Invalid probe target: {target!r}")


def build_allowlisted_command(
    command_id: AllowlistedCommandId,
    *,
    target: str | None = None,
    count: int = 4,
    timeout_ms: int = 2000,
) -> list[str]:
    """Construct exact argument lists for allowlisted read-only OS commands."""
    if command_id == "netsh_interfaces":
        return ["netsh", "wlan", "show", "interfaces"]
    if command_id == "ipconfig_all":
        return ["ipconfig", "/all"]
    if command_id == "ping":
        if target is None:
            raise ValueError("Ping command requires a validated target.")
        safe_target = validate_probe_target(target)
        bounded_count = max(1, min(int(count), 10))
        bounded_timeout_ms = max(250, min(int(timeout_ms), 10_000))
        return ["ping", "-n", str(bounded_count), "-w", str(bounded_timeout_ms), safe_target]
    if command_id == "iperf3":
        if target is None:
            raise ValueError("iPerf3 command requires a validated host target.")
        safe_target = validate_probe_target(target)
        return ["iperf3", "-c", safe_target, "-t", "3", "-J"]
    raise ValueError(f"Unsupported command ID: {command_id}")


def run_allowlisted_command(
    command_id: AllowlistedCommandId,
    *,
    timeout_seconds: float = 5.0,
    target: str | None = None,
    count: int = 4,
    timeout_ms: int = 2000,
) -> CommandExecutionResult:
    """Execute an allowlisted OS command with shell=False and bounded timeout."""
    args = build_allowlisted_command(
        command_id,
        target=target,
        count=count,
        timeout_ms=timeout_ms,
    )
    try:
        completed = subprocess.run(
            args,
            capture_output=True,
            text=False,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
        return CommandExecutionResult(
            command_id=command_id,
            returncode=completed.returncode,
            stdout=decode_windows_bytes(completed.stdout),
            stderr=decode_windows_bytes(completed.stderr),
        )
    except subprocess.TimeoutExpired:
        return CommandExecutionResult(
            command_id=command_id,
            returncode=None,
            stdout="",
            stderr="",
            timed_out=True,
            error=f"Command '{command_id}' timed out after {timeout_seconds:.1f}s.",
        )
    except FileNotFoundError:
        return CommandExecutionResult(
            command_id=command_id,
            returncode=None,
            stdout="",
            stderr="",
            error=f"Required OS command for '{command_id}' was not found.",
        )
    except OSError as exc:
        return CommandExecutionResult(
            command_id=command_id,
            returncode=None,
            stdout="",
            stderr="",
            error=f"OS error running '{command_id}': {exc}",
        )
