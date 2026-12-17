#include <Arduino.h>
#include <NimBLEDevice.h>
#include <Preferences.h>
#include <WebServer.h>
#include <WiFi.h>
#include <WiFiManager.h>
#include <algorithm>
#include <vector>

namespace {
constexpr char kWriteUuid[] = "0000fa02-0000-1000-8000-00805f9b34fb";
constexpr char kNotifyUuid[] = "0000fa03-0000-1000-8000-00805f9b34fb";
constexpr size_t kBleChunk = 244;
constexpr size_t kWindowBytes = 12 * 1024;
constexpr size_t kMaxImageBytes = 96 * 1024;

WebServer server(80);
Preferences preferences;
NimBLEClient* client = nullptr;
NimBLERemoteCharacteristic* writeCharacteristic = nullptr;
NimBLERemoteCharacteristic* notifyCharacteristic = nullptr;
SemaphoreHandle_t ackSemaphore = nullptr;
String panelMac;
volatile bool finalAck = false;
uint32_t lastConnectAttempt = 0;

void notifyCallback(NimBLERemoteCharacteristic*, uint8_t* data, size_t length, bool) {
    if (length >= 5 && data[0] == 0x05 && data[4] == 0x03) finalAck = true;
    if (ackSemaphore) xSemaphoreGive(ackSemaphore);
}

void drainAcks() {
    while (ackSemaphore && xSemaphoreTake(ackSemaphore, 0) == pdTRUE) {}
    finalAck = false;
}

bool waitWindowAck(uint32_t timeoutMs = 4000) {
    return ackSemaphore && xSemaphoreTake(ackSemaphore, pdMS_TO_TICKS(timeoutMs)) == pdTRUE;
}

bool writeAndWait(const uint8_t* data, size_t length, uint32_t timeoutMs = 4000) {
    if (!writeCharacteristic || !writeCharacteristic->writeValue(data, length, true)) return false;
    return waitWindowAck(timeoutMs);
}

bool isPanelName(const String& name) {
    return name.startsWith("LED_BLE_") || name.startsWith("LED-BLE-") ||
           name.equalsIgnoreCase("BGLight") || name.equalsIgnoreCase("B.K. Light") ||
           name.equalsIgnoreCase("BK Light");
}

bool connectPanel() {
    if (panelMac.isEmpty()) return false;
    if (client && client->isConnected() && writeCharacteristic && notifyCharacteristic) return true;

    writeCharacteristic = nullptr;
    notifyCharacteristic = nullptr;
    if (client) {
        if (client->isConnected()) client->disconnect();
        NimBLEDevice::deleteClient(client);
        client = nullptr;
    }

    client = NimBLEDevice::createClient();
    client->setConnectTimeout(7);
    const NimBLEAddress address(std::string(panelMac.c_str()), BLE_ADDR_RANDOM);
    if (!client->connect(address)) return false;

    NimBLERemoteService* service = client->getService(NimBLEUUID((uint16_t)0x00FA));
    if (!service) {
        client->disconnect();
        return false;
    }
    writeCharacteristic = service->getCharacteristic(NimBLEUUID(kWriteUuid));
    notifyCharacteristic = service->getCharacteristic(NimBLEUUID(kNotifyUuid));
    if (!writeCharacteristic || !notifyCharacteristic || !notifyCharacteristic->subscribe(true, notifyCallback)) {
        client->disconnect();
        writeCharacteristic = nullptr;
        notifyCharacteristic = nullptr;
        return false;
    }

    drainAcks();
    const uint8_t handshake[8] = {8, 0, 1, 0x80, 0, 0, 0, 0};
    writeCharacteristic->writeValue(handshake, sizeof(handshake), true);
    waitWindowAck(1200);
    drainAcks();

    const uint8_t powerOn[5] = {5, 0, 7, 1, 1};
    writeCharacteristic->writeValue(powerOn, sizeof(powerOn), true);
    waitWindowAck(800);
    drainAcks();
    return true;
}

uint32_t crc32(const uint8_t* data, size_t length) {
    uint32_t crc = 0xFFFFFFFF;
    for (size_t i = 0; i < length; ++i) {
        crc ^= data[i];
        for (uint8_t bit = 0; bit < 8; ++bit) {
            crc = (crc >> 1) ^ (0xEDB88320 & (-(int32_t)(crc & 1)));
        }
    }
    return ~crc;
}

bool sendImage(const uint8_t* image, size_t imageLength, bool isGif, uint8_t slot) {
    if (!connectPanel() || imageLength == 0 || imageLength > kMaxImageBytes) return false;
    const uint32_t imageCrc = crc32(image, imageLength);

    for (size_t offset = 0, window = 0; offset < imageLength; ++window) {
        const size_t windowLength = std::min(kWindowBytes, imageLength - offset);
        const size_t bodyLength = 13 + windowLength;
        std::vector<uint8_t> packet(bodyLength + 2);
        const uint16_t prefix = static_cast<uint16_t>(bodyLength + 2);
        packet[0] = prefix & 0xFF;
        packet[1] = (prefix >> 8) & 0xFF;
        packet[2] = isGif ? 0x03 : 0x02;
        packet[3] = 0x00;
        packet[4] = window == 0 ? 0x00 : 0x02;
        packet[5] = imageLength & 0xFF;
        packet[6] = (imageLength >> 8) & 0xFF;
        packet[7] = (imageLength >> 16) & 0xFF;
        packet[8] = (imageLength >> 24) & 0xFF;
        packet[9] = imageCrc & 0xFF;
        packet[10] = (imageCrc >> 8) & 0xFF;
        packet[11] = (imageCrc >> 16) & 0xFF;
        packet[12] = (imageCrc >> 24) & 0xFF;
        packet[13] = isGif ? 0x02 : 0x00;
        packet[14] = slot;
        memcpy(packet.data() + 15, image + offset, windowLength);

        drainAcks();
        for (size_t pos = 0; pos < packet.size(); pos += kBleChunk) {
            const size_t count = std::min(kBleChunk, packet.size() - pos);
            if (!writeCharacteristic->writeValue(packet.data() + pos, count, true)) return false;
        }
        if (!waitWindowAck()) return false;
        offset += windowLength;
    }

    if (!finalAck) waitWindowAck(800);
    return true;
}

bool setPanelBrightness(uint8_t value) {
    if (!connectPanel()) return false;
    const uint8_t command[5] = {5, 0, 4, 0x80, value};
    drainAcks();
    return writeAndWait(command, sizeof(command), 2000);
}

String jsonEscape(const String& value) {
    String safe;
    for (size_t i = 0; i < value.length(); ++i) {
        const char c = value[i];
        if (c == '"' || c == '\\') safe += '\\';
        if (c >= 0x20) safe += c;
    }
    return safe;
}

void handleHome() {
    static const char page[] PROGMEM = R"HTML(<!doctype html><html><head><meta name="viewport" content="width=device-width,initial-scale=1"><title>LED Companion Bridge</title><style>body{font:16px system-ui;max-width:600px;margin:40px auto;padding:0 18px;background:#171c1d;color:#e8efed}button,input{font:inherit;padding:12px;border-radius:8px;border:1px solid #394344;background:#242b2c;color:inherit}button{cursor:pointer}input{width:100%;box-sizing:border-box;margin:12px 0}.row{display:flex;gap:10px}#status{color:#a9b8b3;margin:20px 0}</style></head><body><h1>LED Companion Bridge</h1><p id="status">Loading…</p><label>iPixel panel MAC address</label><input id="mac" placeholder="92:03:EA:DF:8C:3C"><div class="row"><button onclick="scan()">Scan panels</button><button onclick="save()">Save panel</button></div><div id="devices"></div><script>async function status(){let r=await fetch('/status'),s=await r.json();document.querySelector('#status').textContent='Bridge '+(s.panel_connected?'connected to panel':'online · waiting for panel');document.querySelector('#mac').value=s.panel_mac||''}async function scan(){document.querySelector('#devices').textContent='Scanning…';let r=await fetch('/scan'),a=await r.json();document.querySelector('#devices').innerHTML=a.map(x=>`<p><button onclick="document.querySelector('#mac').value='${x.address}'">${x.name} · ${x.address} · ${x.rssi} dBm</button></p>`).join('')||'No compatible panels found'}async function save(){let r=await fetch('/panel',{method:'POST',body:document.querySelector('#mac').value});document.querySelector('#status').textContent=await r.text();setTimeout(status,1000)}status()</script></body></html>)HTML";
    server.send_P(200, "text/html; charset=utf-8", page);
}

void handleStatus() {
    const bool online = client && client->isConnected() && writeCharacteristic && notifyCharacteristic;
    const String body = String("{\"panel_connected\":") + (online ? "true" : "false") +
        ",\"panel_mac\":\"" + jsonEscape(panelMac) + "\",\"ip\":\"" + WiFi.localIP().toString() + "\"}";
    server.send(200, "application/json", body);
}

void handleScan() {
    NimBLEScan* scanner = NimBLEDevice::getScan();
    scanner->setActiveScan(true);
    scanner->setInterval(100);
    scanner->setWindow(80);
    NimBLEScanResults results = scanner->getResults(4500, false);
    String body = "[";
    bool first = true;
    for (int i = 0; i < results.getCount(); ++i) {
        const NimBLEAdvertisedDevice* device = results.getDevice(i);
        if (!device) continue;
        const String name = String(device->getName().c_str());
        if (!isPanelName(name)) continue;
        if (!first) body += ',';
        first = false;
        body += "{\"name\":\"" + jsonEscape(name) + "\",\"address\":\"" +
            String(device->getAddress().toString().c_str()) + "\",\"rssi\":" + String(device->getRSSI()) + "}";
    }
    body += ']';
    scanner->clearResults();
    server.send(200, "application/json", body);
}

void handleSetPanel() {
    String address = server.arg("plain");
    address.trim();
    if (address.length() != 17) {
        server.send(400, "text/plain", "Enter a valid Bluetooth MAC address.");
        return;
    }
    panelMac = address;
    preferences.putString("panel_mac", panelMac);
    if (client && client->isConnected()) client->disconnect();
    writeCharacteristic = nullptr;
    notifyCharacteristic = nullptr;
    lastConnectAttempt = 0;
    const bool connected = connectPanel();
    server.send(connected ? 200 : 503, "text/plain", connected ? "Panel saved and connected." : "Panel saved; connection retrying.");
}

void handleFrame() {
    if (!connectPanel()) {
        server.send(503, "text/plain", "iPixel panel is not connected.");
        return;
    }
    String body = server.arg("plain");
    if (body.isEmpty() || body.length() > kMaxImageBytes) {
        server.send(413, "text/plain", "Image is empty or exceeds the 96 KB bridge limit.");
        return;
    }
    const bool gif = server.header("X-Image-Format").equalsIgnoreCase("gif");
    const long requestedSlot = server.header("X-Save-Slot").toInt();
    const uint8_t slot = static_cast<uint8_t>(requestedSlot < 0 ? 0 : requestedSlot > 255 ? 255 : requestedSlot);
    const bool sent = sendImage(reinterpret_cast<const uint8_t*>(body.c_str()), body.length(), gif, slot);
    server.send(sent ? 200 : 504, "text/plain", sent ? "Frame sent." : "Panel did not acknowledge frame.");
}

void handleBrightness() {
    const int value = server.arg("plain").toInt();
    if (value < 0 || value > 100) {
        server.send(400, "text/plain", "Brightness must be between 0 and 100.");
        return;
    }
    const bool sent = setPanelBrightness(static_cast<uint8_t>(value));
    server.send(sent ? 200 : 503, "text/plain", sent ? "Brightness updated." : "Panel did not acknowledge brightness.");
}

void configureHttpServer() {
    const char* headers[] = {"X-Image-Format", "X-Save-Slot"};
    server.collectHeaders(headers, 2);
    server.on("/", HTTP_GET, handleHome);
    server.on("/status", HTTP_GET, handleStatus);
    server.on("/scan", HTTP_GET, handleScan);
    server.on("/panel", HTTP_POST, handleSetPanel);
    server.on("/frame", HTTP_POST, handleFrame);
    server.on("/brightness", HTTP_POST, handleBrightness);
    server.onNotFound([] { server.send(404, "text/plain", "Not found"); });
    server.begin();
}
}  // namespace

void setup() {
    Serial.begin(115200);
    ackSemaphore = xSemaphoreCreateBinary();
    preferences.begin("ledcompanion", false);
    panelMac = preferences.getString("panel_mac", "");

    WiFiManager wifi;
    wifi.setConfigPortalTimeout(180);
    if (!wifi.autoConnect("LEDCompanion-Setup")) ESP.restart();
    Serial.printf("[wifi] ready at http://%s/\n", WiFi.localIP().toString().c_str());

    NimBLEDevice::init("LED Companion");
    NimBLEDevice::setPower(ESP_PWR_LVL_P9);
    NimBLEDevice::setMTU(247);
    configureHttpServer();
}

void loop() {
    server.handleClient();
    if (!client || !client->isConnected() || !writeCharacteristic || !notifyCharacteristic) {
        const uint32_t now = millis();
        if (!panelMac.isEmpty() && now - lastConnectAttempt >= 5000) {
            lastConnectAttempt = now;
            connectPanel();
        }
    }
    delay(4);
}
