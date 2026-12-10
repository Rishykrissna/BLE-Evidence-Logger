/*
  ESP32-S3 BLE Proximity Evidence Logger

  Uses the BLE API included with the ESP32 Arduino core:
    BLEDevice.h
    BLEScan.h
    BLEAdvertisedDevice.h

  Each device is printed at most once per scan interval. The timestamp is
  elapsed time since boot (millis()), not calendar time.
*/

#include <BLEDevice.h>
#include <BLEScan.h>
#include <BLEAdvertisedDevice.h>

// Scan duration in seconds. A new scan starts after the previous one ends.
constexpr uint32_t SCAN_DURATION_SECONDS = 5;

// Prevent unbounded duplicate records during a single scan.
constexpr size_t MAX_DEVICES_PER_SCAN = 64;

BLEScan* bleScan = nullptr;
String seenAddresses[MAX_DEVICES_PER_SCAN];
size_t seenDeviceCount = 0;

void printElapsedTime(uint32_t elapsedMilliseconds) {
  const uint32_t totalSeconds = elapsedMilliseconds / 1000UL;
  const uint32_t hours = totalSeconds / 3600UL;
  const uint32_t minutes = (totalSeconds % 3600UL) / 60UL;
  const uint32_t seconds = totalSeconds % 60UL;

  Serial.printf("%02lu:%02lu:%02lu", 
                static_cast<unsigned long>(hours),
                static_cast<unsigned long>(minutes),
                static_cast<unsigned long>(seconds));
}

bool wasAlreadyReported(const String& address) {
  for (size_t index = 0; index < seenDeviceCount; ++index) {
    if (seenAddresses[index] == address) {
      return true;
    }
  }

  if (seenDeviceCount >= MAX_DEVICES_PER_SCAN) {
    // Keep the output bounded if an unusually crowded scan is encountered.
    return true;
  }

  seenAddresses[seenDeviceCount++] = address;
  return false;
}

class EvidenceAdvertisedDeviceCallbacks : public BLEAdvertisedDeviceCallbacks {
 public:
  void onResult(BLEAdvertisedDevice advertisedDevice) override {
    const String address = advertisedDevice.getAddress().toString().c_str();

    // A device can advertise multiple packets during one scan. Print once.
    if (wasAlreadyReported(address)) {
      return;
    }

    const String deviceName = advertisedDevice.haveName()
                                  ? advertisedDevice.getName()
                                  : String("Unknown");
    const int rssi = advertisedDevice.getRSSI();
    const uint32_t timestamp = millis();

    Serial.println();
    Serial.println(F("----------------------------------------"));
    Serial.println(F("BLE DEVICE DETECTED"));
    Serial.println(F("----------------------------------------"));
    Serial.print(F("Device Name : "));
    Serial.println(deviceName);
    Serial.print(F("MAC Address : "));
    Serial.println(address);
    Serial.print(F("RSSI        : "));
    Serial.print(rssi);
    Serial.println(F(" dBm"));
    Serial.print(F("Timestamp   : "));
    printElapsedTime(timestamp);
    Serial.println(F(" since startup"));
    Serial.println(F("----------------------------------------"));
  }
};

void setup() {
  Serial.begin(115200);
  delay(200);

  Serial.println();
  Serial.println(F("ESP32-S3 BLE Proximity Evidence Logger"));
  Serial.println(F("Timestamp is elapsed time since startup."));
  Serial.println(F("Starting BLE scan..."));

  BLEDevice::init("");
  bleScan = BLEDevice::getScan();
  bleScan->setAdvertisedDeviceCallbacks(
      new EvidenceAdvertisedDeviceCallbacks(), true);
  bleScan->setActiveScan(true);
  bleScan->setInterval(100);
  bleScan->setWindow(80);
}

void loop() {
  // Reset the per-scan de-duplication list before every scan interval.
  seenDeviceCount = 0;

  Serial.println();
  Serial.println(F("========== STARTING BLE SCAN =========="));

  bleScan->start(SCAN_DURATION_SECONDS, false);

  Serial.println(F("========== SCAN COMPLETE =============="));
  Serial.print(F("Unique devices found: "));
  Serial.println(static_cast<unsigned int>(seenDeviceCount));

  // Release scan results before the next scan to keep memory stable.
  bleScan->clearResults();
  delay(1000);
}
