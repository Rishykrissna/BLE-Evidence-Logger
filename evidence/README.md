# BLE Proximity Evidence Logger

A desktop dashboard for receiving BLE observations from an ESP32-S3 over USB
serial, collecting timestamped CSV evidence, and generating SHA-256 sidecars.
The dashboard uses Python's built-in Tkinter/ttk toolkit; the serial protocol
and evidence modules remain separate from the interface.

## Setup

Python 3.10 or newer is recommended. From this folder:

```text
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
```

Tkinter is included with standard Windows Python installations. The only
third-party dependency is pyserial.

## Run the desktop dashboard

```text
py main.py
```

Select the ESP32-S3 COM port (115200 baud) and connect. Start evidence
collection to write incoming valid BLE records to a new CSV. Stop collection
to flush the file and generate its SHA-256 sidecar. Evidence is stored in the
`evidence` folder. Existing files are never reused or overwritten. The Live
BLE Monitoring, Evidence Logs, RSSI Analysis, and About Project pages are
available in the sidebar without restarting the current session.

RSSI thresholds retain the existing classification: Strong at -60 dBm or
higher, Medium from -75 dBm up to but not including -60 dBm, and Weak below
-75 dBm. RSSI is a signal-strength measurement and does not provide an exact
physical distance. Timestamps in evidence CSV files use the laptop's local
clock.

## Analyze saved evidence

```text
py main.py --analyze
py main.py --analyze --device c6:4a:7a:b3:23:b1
py main.py --analyze --output-dir evidence --analysis-output-dir reports
```

The analysis command saves a separate per-device summary CSV. The original
evidence CSV and SHA-256 sidecars are not modified.

## Legacy terminal capture

The earlier terminal capture loop remains available:

```text
py main.py --cli
py main.py --cli --port COM8
```

The parser accepts the one-line `Address: ... | RSSI: ... dBm` format and the
current sketch's multi-line `Device Name`, `MAC Address`, and `RSSI` output.
