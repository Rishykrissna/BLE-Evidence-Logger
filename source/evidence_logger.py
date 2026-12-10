"""CSV evidence-session writer and SHA-256 finalizer."""

import csv
from datetime import datetime
import hashlib
import os
from pathlib import Path

from ble_parser import BleRecord


class EvidenceLogger:
    def __init__(self, output_dir: Path) -> None:
        output_dir.mkdir(parents=True, exist_ok=True)
        session_name = datetime.now().strftime("evidence_%Y%m%d_%H%M%S")
        suffix = 1
        while (
            (output_dir / f"{session_name}.csv").exists()
            or (output_dir / f"{session_name}.sha256.txt").exists()
        ):
            session_name = f"{datetime.now().strftime('evidence_%Y%m%d_%H%M%S')}_{suffix}"
            suffix += 1
        self.csv_path = output_dir / f"{session_name}.csv"
        self.hash_path = output_dir / f"{session_name}.sha256.txt"
        self._file = self.csv_path.open("w", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(
            self._file,
            fieldnames=[
                "Record ID",
                "Timestamp",
                "Device Name",
                "BLE Device Address",
                "RSSI (dBm)",
            ],
        )
        self._writer.writeheader()
        self._file.flush()
        self.record_count = 0

    def write_record(self, record: BleRecord) -> None:
        self.record_count += 1
        self._writer.writerow(
            {
                "Record ID": self.record_count,
                "Timestamp": datetime.now().astimezone().isoformat(timespec="seconds"),
                "Device Name": record.name or "Unknown",
                "BLE Device Address": record.address,
                "RSSI (dBm)": record.rssi,
            }
        )
        self._file.flush()
        os.fsync(self._file.fileno())

    def finalize(self) -> Path:
        if not self._file.closed:
            self._file.flush()
            os.fsync(self._file.fileno())
            self._file.close()

        digest = hashlib.sha256()
        with self.csv_path.open("rb") as csv_file:
            for chunk in iter(lambda: csv_file.read(1024 * 1024), b""):
                digest.update(chunk)

        # Exclusive creation protects a pre-existing evidence hash sidecar.
        with self.hash_path.open("x", encoding="utf-8") as hash_file:
            hash_file.write(
                f"SHA-256: {digest.hexdigest()}\nFile: {self.csv_path.name}\n"
            )
        return self.hash_path
