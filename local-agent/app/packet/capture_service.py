from __future__ import annotations

import os
import platform
import re
import signal
import subprocess
import tempfile
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import psutil

from app.core.config import LocalAgentSettings
from app.models.packet import (
    CaptureState,
    PacketAnalysisReport,
    PacketCaptureStartRequest,
    PacketCaptureStatusResponse,
)
from app.packet.tshark_detector import TSharkDetector, resolve_tshark_executable

_PACKET_COUNTER_RE = re.compile(r"(\d+)\s*$")


class CaptureBusyError(Exception):
    """Raised when a capture is already running."""


class CaptureValidationError(Exception):
    """Raised when capture prerequisites or parameters are invalid."""


class CaptureNotFoundError(Exception):
    """Raised when a capture_id is unknown or its file no longer exists."""


@dataclass
class ManagedCaptureRecord:
    """In-memory metadata for a bounded local packet capture."""

    capture_id: str
    interface_id: str
    interface_name: str
    file_path: Path
    duration_limit_seconds: int
    max_packets: int
    state: CaptureState = "STARTING"
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    started_monotonic: float = field(default_factory=time.monotonic)
    packet_count: int = 0
    file_size_bytes: int = 0
    error: str | None = None
    process: subprocess.Popen[bytes] | None = None
    analysis: PacketAnalysisReport | None = None


def _count_packets_fast(tshark_exe: str, pcap_path: Path) -> int:
    """Count packets in a completed capture via TShark without holding locks."""
    if not pcap_path.is_file() or pcap_path.stat().st_size == 0:
        return 0
    try:
        completed = subprocess.run(
            [tshark_exe, "-n", "-r", str(pcap_path), "-T", "fields", "-e", "frame.number"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10.0,
            shell=False,
            check=False,
        )
        if completed.returncode == 0 and completed.stdout:
            return sum(1 for line in completed.stdout.splitlines() if line.strip())
    except (subprocess.SubprocessError, OSError):
        pass
    return 0


def _terminate_capture_tree(proc: subprocess.Popen[bytes]) -> None:
    """Gracefully stop tshark and any child dumpcap process so PCAPNG flushes cleanly."""
    if proc.poll() is not None:
        return

    if platform.system() == "Windows":
        # Stop child dumpcap gently first (if spawned by tshark) or send CTRL_BREAK to process group.
        try:
            parent = psutil.Process(proc.pid)
            children = parent.children(recursive=True)
            for child in children:
                if "dumpcap" in child.name().lower():
                    child.terminate()
        except psutil.Error:
            pass

        try:
            os.kill(proc.pid, signal.CTRL_BREAK_EVENT)
        except OSError:
            proc.terminate()
    else:
        proc.terminate()

    try:
        proc.wait(timeout=4.0)
        return
    except subprocess.TimeoutExpired:
        pass

    try:
        parent = psutil.Process(proc.pid)
        for child in parent.children(recursive=True):
            child.kill()
        parent.kill()
    except psutil.Error:
        proc.kill()

    try:
        proc.wait(timeout=2.0)
    except subprocess.TimeoutExpired:
        pass


class PacketCaptureManager:
    """Thread-safe local packet capture manager with bounded duration, size, and single-flight lock."""

    def __init__(
        self,
        settings: LocalAgentSettings,
        detector: TSharkDetector | None = None,
        *,
        max_retained_captures: int = 6,
    ) -> None:
        self._settings = settings
        self._detector = detector or TSharkDetector(configured_path=settings.tshark_path)
        self._max_retained = max_retained_captures
        base_dir = (
            Path(settings.packet_capture_dir)
            if settings.packet_capture_dir
            else Path(tempfile.gettempdir()) / "wifi_doctor_captures"
        )
        self._capture_dir = base_dir
        self._capture_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._records: dict[str, ManagedCaptureRecord] = {}
        self._active_capture_id: str | None = None

    @property
    def capture_dir(self) -> Path:
        return self._capture_dir

    def _evict_old_records_locked(self) -> None:
        while len(self._records) > self._max_retained:
            oldest_id = next(iter(self._records))
            if oldest_id == self._active_capture_id:
                break
            old = self._records.pop(oldest_id)
            try:
                if old.file_path.exists():
                    old.file_path.unlink()
            except OSError:
                pass

    def _to_status(self, rec: ManagedCaptureRecord) -> PacketCaptureStatusResponse:
        if rec.file_path.is_file():
            try:
                rec.file_size_bytes = rec.file_path.stat().st_size
            except OSError:
                pass

        elapsed: float | None = None
        if rec.completed_at is not None:
            elapsed = round((rec.completed_at - rec.started_at).total_seconds(), 2)
        elif rec.state in {"STARTING", "CAPTURING", "STOPPING"}:
            elapsed = round(time.monotonic() - rec.started_monotonic, 2)

        return PacketCaptureStatusResponse(
            capture_id=rec.capture_id,
            state=rec.state,
            interface_id=rec.interface_id,
            interface_name=rec.interface_name,
            started_at=rec.started_at,
            completed_at=rec.completed_at,
            duration_limit_seconds=rec.duration_limit_seconds,
            max_packets=rec.max_packets,
            elapsed_seconds=elapsed,
            packet_count=rec.packet_count,
            file_size_bytes=rec.file_size_bytes,
            file_ready=rec.state == "COMPLETED" and rec.file_path.is_file() and rec.file_size_bytes > 0,
            error=rec.error,
        )

    def get_status(self) -> PacketCaptureStatusResponse:
        with self._lock:
            if not self._records:
                return PacketCaptureStatusResponse(state="IDLE")
            target_id = self._active_capture_id or next(reversed(self._records))
            return self._to_status(self._records[target_id])

    def get_capture_record(self, capture_id: str) -> ManagedCaptureRecord:
        with self._lock:
            rec = self._records.get(capture_id)
            if rec is None:
                raise CaptureNotFoundError(f"Capture '{capture_id}' was not found.")
            return rec

    def get_capture_result(self, capture_id: str) -> tuple[PacketCaptureStatusResponse, PacketAnalysisReport | None]:
        with self._lock:
            rec = self._records.get(capture_id)
            if rec is None:
                raise CaptureNotFoundError(f"Capture '{capture_id}' was not found.")
            return self._to_status(rec), rec.analysis

    def store_analysis(self, capture_id: str, report: PacketAnalysisReport) -> None:
        with self._lock:
            rec = self._records.get(capture_id)
            if rec is not None:
                rec.analysis = report

    def start_capture(self, req: PacketCaptureStartRequest) -> PacketCaptureStatusResponse:
        if not req.user_consent:
            raise CaptureValidationError(
                "Explicit user consent (user_consent=true) is required before starting packet capture."
            )

        tshark_exe = resolve_tshark_executable(self._settings.tshark_path)
        if not tshark_exe:
            raise CaptureValidationError(
                "Wireshark TShark executable not found. Install Wireshark with Npcap first."
            )

        iface_inv = self._detector.list_interfaces()
        if iface_inv.tshark.npcap_available is False:
            raise CaptureValidationError(
                iface_inv.tshark.warnings[0]
                if iface_inv.tshark.warnings
                else "Npcap capture driver is unavailable."
            )

        matched_iface = next(
            (
                item
                for item in iface_inv.interfaces
                if item.is_capturable
                and req.interface_id.strip()
                in {item.device_name, item.friendly_name, str(item.index)}
            ),
            None,
        )
        if matched_iface is None:
            raise CaptureValidationError(
                f"Capture interface '{req.interface_id}' is not a valid capturable interface."
            )

        bounded_duration = max(5, min(req.duration_seconds, self._settings.packet_max_duration_seconds))
        bounded_packets = max(50, min(req.max_packets, self._settings.packet_max_packets))
        max_kb = max(256, self._settings.packet_max_file_mb * 1024)

        with self._lock:
            if self._active_capture_id is not None:
                active = self._records.get(self._active_capture_id)
                if active and active.state in {"STARTING", "CAPTURING", "STOPPING"}:
                    raise CaptureBusyError(
                        f"Capture '{active.capture_id}' is already {active.state}. Stop it before starting a new one."
                    )

            capture_id = f"cap-{uuid.uuid4().hex[:12]}"
            output_path = (self._capture_dir / f"{capture_id}.pcapng").resolve()
            record = ManagedCaptureRecord(
                capture_id=capture_id,
                interface_id=matched_iface.device_name,
                interface_name=matched_iface.friendly_name,
                file_path=output_path,
                duration_limit_seconds=bounded_duration,
                max_packets=bounded_packets,
                state="STARTING",
            )
            self._records[capture_id] = record
            self._active_capture_id = capture_id
            self._evict_old_records_locked()

        cmd = [
            tshark_exe,
            "-n",
            "-i",
            matched_iface.device_name,
            "-w",
            str(output_path),
            "-a",
            f"duration:{bounded_duration}",
            "-a",
            f"filesize:{max_kb}",
            "-c",
            str(bounded_packets),
        ]

        popen_kwargs: dict[str, object] = {
            "stdout": subprocess.PIPE,
            "stderr": subprocess.PIPE,
            "shell": False,
        }
        if platform.system() == "Windows":
            popen_kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP

        try:
            proc = subprocess.Popen(cmd, **popen_kwargs)  # type: ignore[arg-type]
        except (OSError, ValueError) as exc:
            with self._lock:
                record.state = "FAILED"
                record.completed_at = datetime.now(UTC)
                record.error = f"Failed to launch TShark capture: {exc}"
                self._active_capture_id = None
            return self._to_status(record)

        with self._lock:
            record.process = proc
            record.state = "CAPTURING"

        monitor_thread = threading.Thread(
            target=self._monitor_capture,
            args=(record, tshark_exe),
            daemon=True,
        )
        monitor_thread.start()

        with self._lock:
            return self._to_status(record)

    def _monitor_capture(self, record: ManagedCaptureRecord, tshark_exe: str) -> None:
        proc = record.process
        if proc is None:
            return

        stderr_lines: list[str] = []

        def _drain_stderr() -> None:
            if proc.stderr is None:
                return
            buffer = b""
            while True:
                chunk = proc.stderr.read(128)
                if not chunk:
                    break
                buffer += chunk
                # TShark writes live packet counts separated by \r or \n.
                parts = re.split(rb"[\r\n]+", buffer)
                buffer = parts[-1]
                for part in parts[:-1]:
                    text = part.decode("utf-8", errors="replace").strip()
                    if not text:
                        continue
                    match = _PACKET_COUNTER_RE.fullmatch(text)
                    if match:
                        with self._lock:
                            record.packet_count = max(record.packet_count, int(match.group(1)))
                    elif "you don't have permission to read the file" not in text.lower():
                        stderr_lines.append(text)

        drain_thread = threading.Thread(target=_drain_stderr, daemon=True)
        drain_thread.start()

        deadline = record.started_monotonic + record.duration_limit_seconds + 8.0
        timed_out = False
        while proc.poll() is None:
            if time.monotonic() > deadline:
                timed_out = True
                _terminate_capture_tree(proc)
                break
            time.sleep(0.25)

        drain_thread.join(timeout=2.0)

        final_packets = _count_packets_fast(tshark_exe, record.file_path)
        file_exists = record.file_path.is_file()
        file_size = record.file_path.stat().st_size if file_exists else 0

        stderr_text = " | ".join(stderr_lines[-5:])
        with self._lock:
            if final_packets > 0:
                record.packet_count = final_packets
            record.file_size_bytes = file_size
            record.completed_at = datetime.now(UTC)

            # A capture stopped gracefully or finishing with valid PCAPNG bytes succeeds.
            if file_exists and file_size >= 28 and (
                proc.returncode == 0 or record.state == "STOPPING" or final_packets > 0
            ):
                record.state = "COMPLETED"
                if timed_out and not record.error:
                    record.error = "Capture reached safety timeout and flushed partial capture."
            else:
                record.state = "FAILED"
                if "permission" in stderr_text.lower() or "access is denied" in stderr_text.lower():
                    record.error = f"Capture permission denied: {stderr_text}"
                elif stderr_text:
                    record.error = stderr_text
                elif timed_out:
                    record.error = "Capture watchdog timeout elapsed before packets were saved."
                else:
                    record.error = f"TShark capture exited with code {proc.returncode}."

            if self._active_capture_id == record.capture_id:
                self._active_capture_id = None

    def stop_capture(self) -> PacketCaptureStatusResponse:
        with self._lock:
            if self._active_capture_id is None:
                if not self._records:
                    return PacketCaptureStatusResponse(state="IDLE")
                latest = self._records[next(reversed(self._records))]
                return self._to_status(latest)

            rec = self._records[self._active_capture_id]
            proc = rec.process
            if rec.state not in {"STARTING", "CAPTURING"}:
                return self._to_status(rec)
            rec.state = "STOPPING"

        if proc is not None:
            _terminate_capture_tree(proc)

        # Wait briefly for monitor thread to finalize file & state.
        for _ in range(25):
            with self._lock:
                if rec.state in {"COMPLETED", "FAILED"}:
                    return self._to_status(rec)
            time.sleep(0.2)

        with self._lock:
            return self._to_status(rec)

    def cleanup_all(self) -> None:
        with self._lock:
            for rec in self._records.values():
                if rec.process and rec.process.poll() is None:
                    _terminate_capture_tree(rec.process)
                try:
                    if rec.file_path.exists():
                        rec.file_path.unlink()
                except OSError:
                    pass
            self._records.clear()
            self._active_capture_id = None
