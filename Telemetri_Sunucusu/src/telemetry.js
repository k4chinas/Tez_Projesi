const { normalizeIncomingPayload } = require('./payload-normalize');
const { validateTelemetry } = require('./validator');

// TCP, HTTP ve simülasyon aynı yoldan geçiyor: düzelt, kaydet, arayüze yayınla
function createTelemetryHandler(io, store, device) {
  return function handleTelemetry(payload, src) {
    const data = validateTelemetry(normalizeIncomingPayload(payload));
    const now = new Date();
    const row = { ...data, src, received_at: now.toISOString() };
    store.insertTelemetry(row);
    if (src === 'live') device.touch();
    io.emit('telemetry', { ...row, server_ts: now.getTime() });
  };
}

module.exports = { createTelemetryHandler };
