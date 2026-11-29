from __future__ import annotations

import os
import platform
import re
import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass

from app.collectors.windows_collector import WindowsTelemetryCollector
from app.core.subprocess_runner import decode_windows_bytes
from app.models.packet import (
    CaptureInterfaceInfo,
    InterfaceCategory,
    PacketInterfacesResponse,
    TSharkStatusInfo,
)

WINDOWS_TSHARK_CANDIDATE_PATHS = (
    r"C:\Program Files\Wireshark\tshark.exe",
    r"C:\Program Files (x86)\Wireshark\tshark.exe",
)

_TSHARK_VERSION_RE = re.compile(r"TShark\s*\(Wireshark\)\s*([0-9]+(?:\.[0-9]+)+)", re.IGNORECASE)
_NPCAP_VERSION_RE = re.compile(r"\+Npcap\s+([0-9]+(?:\.[0-9]+)+)", re.IGNORECASE)
_INTERFACE_LINE_RE = re.compile(r"^\s*(\d+)\.\s+([^\s(]+)(?:\s+\((.+)\))?\s*$")
_NON_CAPTURABLE_DEVICES = {"etwdump", "randpkt", "sshdump", "ciscodump", "udpdump", "wifidump"}


@dataclass(frozen=True, slots=True)
class TSharkCommandOutput:
    returncode: int | None
    stdout: str
    stderr: str
    error: str | None = None


TSharkRunner = Callable[[list[str], float], TSharkCommandOutput]


def default_tshark_runner(args: list[str], timeout_seconds: float = 6.0) -> TSharkCommandOutput:
    """Execute an allowlisted TShark CLI command safely with shell=False."""
    try:
        completed = subprocess.run(
            args,
            capture_output=True,
            text=False,
            timeout=timeout_seconds,
            shell=False,
            check=False,
        )
        return TSharkCommandOutput(
            returncode=completed.returncode,
            stdout=decode_windows_bytes(completed.stdout),
            stderr=decode_windows_bytes(completed.stderr),
        )
    except subprocess.TimeoutExpired:
        return TSharkCommandOutput(
            returncode=None,
            stdout="",
            stderr="",
            error=f"TShark command timed out after {timeout_seconds:.1f}s.",
        )
    except PermissionError:
        return TSharkCommandOutput(
            returncode=None,
            stdout="",
            stderr="",
            error="Permission denied while trying to execute TShark.",
        )
    except FileNotFoundError:
        return TSharkCommandOutput(
            returncode=None,
            stdout="",
            stderr="",
            error="TShark executable was not found.",
        )
    except OSError as exc:
        return TSharkCommandOutput(
            returncode=None,
            stdout="",
            stderr="",
            error=f"OS error launching TShark: {exc}",
        )


def resolve_tshark_executable(
    configured_path: str | None = None,
    *,
    path_exists: Callable[[str], bool] | None = None,
    which_fn: Callable[[str], str | None] | None = None,
) -> str | None:
    """Locate tshark.exe securely without trusting arbitrary shell commands."""
    exists = path_exists or os.path.isfile
    which = which_fn or shutil.which

    if configured_path and configured_path.strip():
        candidate = configured_path.strip().strip('"')
        basename = os.path.basename(candidate).lower()
        if basename in {"tshark.exe", "tshark"} and exists(candidate):
            return candidate
        return None

    from_path = which("tshark")
    if from_path and exists(from_path):
        return from_path

    for standard_path in WINDOWS_TSHARK_CANDIDATE_PATHS:
        if exists(standard_path):
            return standard_path

    return None


def parse_tshark_version(stdout: str) -> tuple[str | None, str | None]:
    """Extract TShark version and Npcap version (if reported) from `tshark -v`."""
    version_match = _TSHARK_VERSION_RE.search(stdout or "")
    npcap_match = _NPCAP_VERSION_RE.search(stdout or "")
    return (
        version_match.group(1) if version_match else None,
        npcap_match.group(1) if npcap_match else None,
    )


def _classify_interface(
    device_name: str,
    friendly_name: str,
    active_wifi_guid: str | None,
    active_wifi_name: str | None,
) -> tuple[InterfaceCategory, bool, bool]:
    """Classify interface type and capture suitability without hardcoding interface numbers."""
    dev_lower = device_name.strip().lower()
    friendly_lower = friendly_name.strip().lower()

    if dev_lower in _NON_CAPTURABLE_DEVICES or "etwdump" in friendly_lower:
        return "other", False, False

    guid_match = False
    if active_wifi_guid:
        clean_guid = active_wifi_guid.strip("{}").lower()
        if clean_guid and clean_guid in dev_lower:
            guid_match = True

    name_match = bool(
        active_wifi_name and friendly_lower == active_wifi_name.strip().lower()
    )
    is_active_wifi = guid_match or name_match

    if is_active_wifi:
        return "wifi", True, True
    if "loopback" in friendly_lower or "npf_loopback" in dev_lower:
        return "loopback", False, True
    if "bluetooth" in friendly_lower:
        return "bluetooth", False, True
    if any(
        token in friendly_lower
        for token in (
            "local area connection*",
            "wi-fi direct",
            "virtual",
            "vethernet",
            "hyper-v",
            "vmware",
            "virtualbox",
            "tap-",
            "wireguard",
            "wintun",
        )
    ):
        return "virtual", False, True
    if any(token in friendly_lower for token in ("wi-fi", "wifi", "wlan", "wireless")):
        return "wifi", False, True
    if "ethernet" in friendly_lower or friendly_lower.startswith("eth"):
        return "ethernet", False, True
    return "other", False, True


def parse_tshark_interfaces(
    stdout: str,
    *,
    active_wifi_guid: str | None = None,
    active_wifi_name: str | None = None,
    active_wifi_description: str | None = None,
) -> list[CaptureInterfaceInfo]:
    """Parse `tshark -D` lines dynamically without assuming fixed interface indices."""
    interfaces: list[CaptureInterfaceInfo] = []
    for raw_line in (stdout or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = _INTERFACE_LINE_RE.match(line)
        if not match:
            continue

        idx = int(match.group(1))
        dev_name = match.group(2).strip()
        friendly = (match.group(3) or dev_name).strip()
        category, is_active_wifi, is_capturable = _classify_interface(
            dev_name, friendly, active_wifi_guid, active_wifi_name
        )
        interfaces.append(
            CaptureInterfaceInfo(
                index=idx,
                device_name=dev_name,
                friendly_name=friendly,
                category=category,
                is_active_wifi=is_active_wifi,
                is_capturable=is_capturable,
                matched_adapter_description=active_wifi_description if is_active_wifi else None,
            )
        )
    return interfaces


def _detect_permission_or_npcap_issue(
    stderr: str,
    returncode: int | None,
    interfaces: list[CaptureInterfaceInfo],
    sys_platform: str,
) -> tuple[bool | None, bool, list[str]]:
    """Distinguish benign Wireshark profile warnings from Npcap/capture permission failures."""
    warnings: list[str] = []
    lowered = (stderr or "").lower()

    has_npf = any("\\device\\npf_" in i.device_name.lower() for i in interfaces)
    npcap_error_text = any(
        phrase in lowered
        for phrase in ("npcap is not installed", "wpcap.dll", "packet.dll", "no interfaces found")
    )
    # Ignore benign user AppData profile file permission warnings when interfaces succeed.
    capture_perm_error = (
        returncode not in (0, None) or len(interfaces) == 0
    ) and any(
        token in lowered
        for token in ("permission denied", "access is denied", "not permitted", "privilege", "npcap")
    )

    if sys_platform == "Windows":
        if npcap_error_text or (not has_npf and len(interfaces) == 0):
            warnings.append(
                "No Npcap capture interfaces detected. Install Npcap (bundled with Wireshark) "
                "and verify capture permissions."
            )
            return False, capture_perm_error, warnings
        if not has_npf and any(i.device_name == "etwdump" for i in interfaces):
            warnings.append(
                "Only ETW/non-Npcap sources appeared; verify Npcap driver is running or start agent with appropriate permissions."
            )
            return False, capture_perm_error, warnings

    if capture_perm_error:
        warnings.append(
            "TShark reported capture permission errors. Ensure your user has Npcap capture access."
        )

    return (True if has_npf else None), capture_perm_error, warnings


class TSharkDetector:
    """Detects local Wireshark TShark binary, version, Npcap availability, and interfaces."""

    def __init__(
        self,
        *,
        configured_path: str | None = None,
        runner: TSharkRunner | None = None,
        path_exists: Callable[[str], bool] | None = None,
        which_fn: Callable[[str], str | None] | None = None,
        telemetry_collector: WindowsTelemetryCollector | None = None,
        platform_name: str | None = None,
    ) -> None:
        self._configured_path = configured_path
        self._run = runner or default_tshark_runner
        self._path_exists = path_exists
        self._which = which_fn
        self._telemetry_collector = telemetry_collector or WindowsTelemetryCollector()
        self._platform_name = platform_name or platform.system()

    def get_tshark_status(self) -> TSharkStatusInfo:
        """Inspect TShark executable and version without running capture."""
        exe = resolve_tshark_executable(
            self._configured_path,
            path_exists=self._path_exists,
            which_fn=self._which,
        )
        if not exe:
            return TSharkStatusInfo(
                installed=False,
                status_message=(
                    "Wireshark TShark was not found at standard Windows paths or PATH. "
                    "Install Wireshark with Npcap or configure LOCAL_AGENT_TSHARK_PATH."
                ),
            )

        ver_out = self._run([exe, "-v"], 5.0)
        if ver_out.error:
            perm_issue = "permission" in ver_out.error.lower() or "denied" in ver_out.error.lower()
            return TSharkStatusInfo(
                installed=True,
                executable_path=exe,
                permission_issue=perm_issue,
                status_message=ver_out.error,
                warnings=[ver_out.error],
            )

        version, npcap_version = parse_tshark_version(ver_out.stdout)
        # Also inspect interface enumeration to confirm Npcap readiness.
        iface_out = self._run([exe, "-D"], 5.0)
        parsed_ifaces = parse_tshark_interfaces(iface_out.stdout)
        npcap_ok, perm_issue, warnings = _detect_permission_or_npcap_issue(
            iface_out.stderr, iface_out.returncode, parsed_ifaces, self._platform_name
        )
        if iface_out.error:
            warnings.append(iface_out.error)

        if npcap_ok is False:
            msg = "TShark found, but Npcap packet capture interfaces are unavailable."
        elif perm_issue:
            msg = "TShark found, but capture interface enumeration encountered a permission error."
        else:
            msg = f"TShark {version or 'installed'} ready with {len(parsed_ifaces)} capture interfaces."

        return TSharkStatusInfo(
            installed=True,
            executable_path=exe,
            version=version,
            npcap_available=npcap_ok,
            npcap_version=npcap_version,
            permission_issue=perm_issue,
            status_message=msg,
            warnings=warnings,
        )

    def list_interfaces(self) -> PacketInterfacesResponse:
        """Enumerate capture interfaces via `tshark -D` and correlate active Wi-Fi adapter."""
        exe = resolve_tshark_executable(
            self._configured_path,
            path_exists=self._path_exists,
            which_fn=self._which,
        )
        if not exe:
            return PacketInterfacesResponse(
                tshark=TSharkStatusInfo(
                    installed=False,
                    status_message="TShark is not installed; capture interfaces unavailable.",
                ),
                interfaces=[],
                recommended_interface=None,
            )

        ver_out = self._run([exe, "-v"], 5.0)
        version, npcap_version = parse_tshark_version(ver_out.stdout)

        iface_out = self._run([exe, "-D"], 5.0)
        if iface_out.error:
            perm_issue = "permission" in iface_out.error.lower()
            return PacketInterfacesResponse(
                tshark=TSharkStatusInfo(
                    installed=True,
                    executable_path=exe,
                    version=version,
                    npcap_available=False if perm_issue else None,
                    npcap_version=npcap_version,
                    permission_issue=perm_issue,
                    status_message=iface_out.error,
                    warnings=[iface_out.error],
                ),
                interfaces=[],
                recommended_interface=None,
            )

        active_guid: str | None = None
        active_name: str | None = None
        active_desc: str | None = None
        try:
            tel = self._telemetry_collector.collect()
            active_name = tel.adapter_name
            active_desc = tel.adapter_description
            if tel.interfaces:
                matched = next((i for i in tel.interfaces if i.name == tel.adapter_name), tel.interfaces[0])
                active_guid = matched.guid
        except (OSError, RuntimeError, ValueError):
            active_guid = None

        interfaces = parse_tshark_interfaces(
            iface_out.stdout,
            active_wifi_guid=active_guid,
            active_wifi_name=active_name,
            active_wifi_description=active_desc,
        )
        npcap_ok, perm_issue, warnings = _detect_permission_or_npcap_issue(
            iface_out.stderr, iface_out.returncode, interfaces, self._platform_name
        )

        recommended = next(
            (i.device_name for i in interfaces if i.is_active_wifi and i.is_capturable),
            None,
        )
        if not recommended:
            recommended = next(
                (i.device_name for i in interfaces if i.category == "wifi" and i.is_capturable),
                None,
            )

        status = TSharkStatusInfo(
            installed=True,
            executable_path=exe,
            version=version,
            npcap_available=npcap_ok,
            npcap_version=npcap_version,
            permission_issue=perm_issue,
            status_message=(
                f"TShark {version or ''} detected {len(interfaces)} capture interfaces."
                if npcap_ok is not False
                else "TShark detected, but Npcap capture driver appears unavailable."
            ).strip(),
            warnings=warnings,
        )
        return PacketInterfacesResponse(
            tshark=status,
            interfaces=interfaces,
            recommended_interface=recommended,
        )
