"""Parse BLE records from the ESP32 serial output."""

from dataclasses import dataclass
import re
from typing import Optional


@dataclass(frozen=True)
class BleRecord:
    """A validated BLE device name/address/RSSI record."""

    name: str
    address: str
    rssi: int


MAC_PATTERN = r"[0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5}"
ONE_LINE_PATTERN = re.compile(
    rf"Address:\s*({MAC_PATTERN})\s*\|\s*RSSI:\s*(-?\d+)\s*dBm",
    re.IGNORECASE,
)
NAMED_ONE_LINE_PATTERN = re.compile(
    rf"Name:\s*(.*?)\s*\|\s*Address:\s*({MAC_PATTERN})\s*\|\s*RSSI:\s*(-?\d+)\s*dBm",
    re.IGNORECASE,
)
ADDRESS_PATTERN = re.compile(rf"(?:Address|MAC Address)\s*:\s*({MAC_PATTERN})", re.IGNORECASE)
RSSI_PATTERN = re.compile(r"RSSI\s*:\s*(-?\d+)\s*dBm", re.IGNORECASE)
NAME_PATTERN = re.compile(r"Device Name\s*:\s*(.*?)\s*$", re.IGNORECASE)


def _make_record(address: str, rssi: str, name: str = "Unknown") -> BleRecord:
    return BleRecord(name=name.strip() or "Unknown", address=address.lower(), rssi=int(rssi))


class BleParser:
    """Parse named one-line records and legacy address/RSSI serial output."""

    def __init__(self) -> None:
        self._pending_address: Optional[str] = None
        self._pending_name = "Unknown"

    def parse_line(self, line: str) -> Optional[BleRecord]:
        """Return a record when a complete valid record is found, else None."""
        named_one_line = NAMED_ONE_LINE_PATTERN.search(line)
        if named_one_line:
            self._pending_address = None
            self._pending_name = "Unknown"
            return _make_record(
                named_one_line.group(2), named_one_line.group(3), named_one_line.group(1)
            )

        one_line = ONE_LINE_PATTERN.search(line)
        if one_line:
            self._pending_address = None
            self._pending_name = "Unknown"
            return _make_record(one_line.group(1), one_line.group(2))

        name_match = NAME_PATTERN.search(line)
        if name_match:
            self._pending_name = name_match.group(1).strip() or "Unknown"

        address_match = ADDRESS_PATTERN.search(line)
        if address_match:
            self._pending_address = address_match.group(1)

        rssi_match = RSSI_PATTERN.search(line)
        if rssi_match and self._pending_address:
            record = _make_record(self._pending_address, rssi_match.group(1), self._pending_name)
            self._pending_address = None
            self._pending_name = "Unknown"
            return record

        return None
