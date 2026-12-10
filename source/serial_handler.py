"""Small pyserial wrapper with clear connection errors."""

from typing import Optional

import serial


class SerialConnectionError(RuntimeError):
    """Raised when the ESP32 serial connection cannot be used."""


class SerialHandler:
    def __init__(self, port: str, baud_rate: int, timeout: float) -> None:
        self.port = port
        self.baud_rate = baud_rate
        self.timeout = timeout
        self._serial: Optional[serial.Serial] = None

    def open(self) -> None:
        if self._serial is not None and self._serial.is_open:
            return
        try:
            self._serial = serial.Serial(
                port=self.port,
                baudrate=self.baud_rate,
                timeout=self.timeout,
                write_timeout=self.timeout,
            )
            if not self._serial.is_open:
                raise serial.SerialException("The serial driver did not open the port")
        except (serial.SerialException, OSError, ValueError) as exc:
            self._serial = None
            detail = str(exc).strip() or exc.__class__.__name__
            if isinstance(exc, PermissionError) or "access is denied" in detail.lower() or "permission" in detail.lower():
                detail = f"{detail}. Close any other program using {self.port}, then try again."
            raise SerialConnectionError(f"Could not open {self.port} at {self.baud_rate} baud: {detail}") from exc

    def read_line(self) -> str:
        if self._serial is None or not self._serial.is_open:
            raise SerialConnectionError("Serial connection is not open")
        try:
            return self._serial.readline().decode("utf-8", errors="replace").strip()
        except (serial.SerialException, OSError) as exc:
            raise SerialConnectionError(f"Serial connection lost: {exc}") from exc

    def close(self) -> None:
        connection, self._serial = self._serial, None
        if connection is not None:
            try:
                if connection.is_open:
                    connection.close()
            except (serial.SerialException, OSError):
                pass
