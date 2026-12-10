"""Analyze saved BLE evidence CSV files and create separate reports."""

import csv
from dataclasses import dataclass
from datetime import datetime, timezone
import math
from pathlib import Path
import re
from typing import Optional


MAC_PATTERN = re.compile(r"^[0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5}$")


@dataclass
class Observation:
    address: str
    rssi: float
    timestamp: Optional[datetime]


@dataclass
class DeviceSummary:
    address: str
    minimum: float
    maximum: float
    average: float
    observations: int
    trend: str
    signal_level: str


def _number(value: str) -> Optional[float]:
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def _read_observations(input_dir: Path) -> list[Observation]:
    observations: list[Observation] = []
    csv_paths = [input_dir] if input_dir.is_file() else sorted(input_dir.glob("*.csv"))
    for csv_path in csv_paths:
        try:
            with csv_path.open("r", newline="", encoding="utf-8-sig") as source:
                for row in csv.DictReader(source):
                    address = (row.get("BLE Device Address") or "").strip().lower()
                    rssi = _number(row.get("RSSI (dBm)"))
                    if not MAC_PATTERN.fullmatch(address) or rssi is None:
                        continue
                    timestamp = None
                    raw_timestamp = (row.get("Timestamp") or "").strip()
                    try:
                        timestamp = datetime.fromisoformat(raw_timestamp)
                        if timestamp.tzinfo is None:
                            timestamp = timestamp.replace(tzinfo=timezone.utc)
                        else:
                            timestamp = timestamp.astimezone(timezone.utc)
                    except ValueError:
                        pass
                    observations.append(Observation(address, rssi, timestamp))
        except (OSError, csv.Error, UnicodeError) as exc:
            print(f"Skipping unreadable CSV {csv_path.name}: {exc}")
    return observations


def _trend(values: list[float]) -> str:
    if len(values) < 2:
        return "fluctuating"
    # Least-squares slope in dBm per observation; a small slope is effectively flat.
    count = len(values)
    x_mean = (count - 1) / 2
    y_mean = sum(values) / count
    denominator = sum((x - x_mean) ** 2 for x in range(count))
    slope = sum((x - x_mean) * (y - y_mean) for x, y in enumerate(values)) / denominator
    if slope > 0.1:
        return "increasing"
    if slope < -0.1:
        return "decreasing"
    return "fluctuating"


def _signal_level(rssi: float) -> str:
    """Classify average RSSI using simple thresholds."""
    if rssi >= -60:
        return "Strong"
    if rssi >= -75:
        return "Medium"
    return "Weak"


def analyze_evidence(
    input_dir: Path,
    output_dir: Optional[Path] = None,
    device: Optional[str] = None,
) -> Path:
    """Create a per-device RSSI summary CSV from saved evidence."""
    input_dir = Path(input_dir)
    output_dir = Path(output_dir) if output_dir else input_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    observations = _read_observations(input_dir)

    if device:
        device = device.strip().lower()
        if not MAC_PATTERN.fullmatch(device):
            raise ValueError("Device filter must be a BLE MAC address, such as aa:bb:cc:dd:ee:ff")
        observations = [item for item in observations if item.address == device]
        if not observations:
            raise ValueError(f"No valid RSSI observations found for {device}")
    elif not observations:
        raise ValueError(f"No valid RSSI observations found in {input_dir}")

    by_device: dict[str, list[Observation]] = {}
    for item in observations:
        by_device.setdefault(item.address, []).append(item)
    summaries = []
    for address, items in sorted(by_device.items()):
        ordered_items = sorted(
            items,
            key=lambda item: item.timestamp or datetime.max.replace(tzinfo=timezone.utc),
        )
        values = [item.rssi for item in ordered_items]
        average = sum(values) / len(values)
        timed_values = [item.rssi for item in ordered_items if item.timestamp is not None]
        summaries.append(
            DeviceSummary(
                address, min(values), max(values), average, len(values),
                _trend(timed_values) if len(timed_values) > 1 else "fluctuating",
                _signal_level(average)
            )
        )

    suffix = f"_{device.replace(':', '-') }" if device else ""
    summary_path = output_dir / f"rssi_analysis{suffix}.csv"
    with summary_path.open("w", newline="", encoding="utf-8") as report:
        writer = csv.writer(report)
        writer.writerow(["BLE Device Address", "Minimum RSSI (dBm)", "Maximum RSSI (dBm)", "Average RSSI (dBm)", "Observations", "Trend", "Signal Level"])
        for summary in summaries:
            writer.writerow([summary.address, f"{summary.minimum:.2f}", f"{summary.maximum:.2f}", f"{summary.average:.2f}", summary.observations, summary.trend, summary.signal_level])

    return summary_path


def format_summary(summary_path: Path) -> str:
    """Read a generated report as a concise terminal summary."""
    with Path(summary_path).open("r", newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    if not rows:
        return "No valid BLE RSSI observations were found."
    lines = ["RSSI analysis by BLE device:"]
    for row in rows:
        lines.append(
            f"  {row['BLE Device Address']}: {row['Signal Level']} signal "
            f"(average {row['Average RSSI (dBm)']} dBm; "
            f"min {row['Minimum RSSI (dBm)']}, max {row['Maximum RSSI (dBm)']} dBm; "
            f"{row['Observations']} observations; trend {row['Trend']})"
        )
    return "\n".join(lines)
