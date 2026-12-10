"""BLE evidence logger desktop application and saved-evidence analyzer."""

import argparse
from pathlib import Path

from ble_parser import BleParser
from config import (
    DEFAULT_BAUD_RATE,
    DEFAULT_EVIDENCE_DIR,
    DEFAULT_PORT,
    SERIAL_TIMEOUT_SECONDS,
)
from evidence_logger import EvidenceLogger
from rssi_analyzer import analyze_evidence, format_summary
from serial_handler import SerialConnectionError, SerialHandler


def launch_gui() -> int:
    from ui import EvidenceLoggerApp

    EvidenceLoggerApp().run()
    return 0


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Log BLE evidence from an ESP32 serial port")
    parser.add_argument("--port", default=DEFAULT_PORT, help="Serial port (default: COM7)")
    parser.add_argument("--baud", type=int, default=DEFAULT_BAUD_RATE)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_EVIDENCE_DIR)
    parser.add_argument(
        "--analyze", action="store_true", help="Analyze saved evidence CSV files instead of starting serial logging"
    )
    parser.add_argument("--device", help="Limit analysis to this BLE MAC address")
    parser.add_argument("--analysis-output-dir", type=Path, help="Folder for the separate analysis summary CSV")
    parser.add_argument("--cli", action="store_true", help="Run the legacy terminal capture interface")
    return parser.parse_args()


def main() -> int:
    args = parse_arguments()
    if not args.analyze and not args.cli:
        return launch_gui()
    if args.analyze:
        try:
            summary_path = analyze_evidence(
                args.output_dir, args.analysis_output_dir, args.device
            )
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"RSSI analysis failed: {exc}")
            return 1
        print("RSSI analysis complete")
        print(f"Summary CSV: {summary_path}")
        print("\n" + format_summary(summary_path))
        return 0

    serial_handler = SerialHandler(args.port, args.baud, SERIAL_TIMEOUT_SECONDS)
    logger = EvidenceLogger(args.output_dir)
    parser = BleParser()

    print("ESP32-S3 BLE Evidence Logger")
    print(f"Connection status: connecting to {args.port} at {args.baud} baud")
    print(f"Output file: {logger.csv_path}")

    try:
        serial_handler.open()
        print("Connection status: connected")
        print("Press Ctrl+C to stop safely.\n")

        while True:
            line = serial_handler.read_line()
            if not line:
                continue

            record = parser.parse_line(line)
            if record is None:
                continue

            logger.write_record(record)
            print(
                f"Records captured: {logger.record_count} | "
                f"Latest detected BLE address: {record.address} | "
                f"Latest RSSI: {record.rssi} dBm | "
                f"Output: {logger.csv_path}"
            )

    except KeyboardInterrupt:
        print("\nStopping safely...")
    except SerialConnectionError as exc:
        print(f"Connection status: error - {exc}")
        return 1
    finally:
        serial_handler.close()
        hash_path = logger.finalize()
        print(f"Records captured: {logger.record_count}")
        print(f"CSV output: {logger.csv_path}")
        print(f"SHA-256 output: {hash_path}")
        try:
            summary_path = analyze_evidence(
                logger.csv_path,
                args.output_dir / "analysis",
            )
            print("\n" + format_summary(summary_path))
            print(f"Analysis CSV: {summary_path}")
        except (OSError, ValueError, RuntimeError) as exc:
            print(f"RSSI analysis unavailable: {exc}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
