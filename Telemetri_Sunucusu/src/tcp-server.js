const net = require('net');

const MAX_LINE = 8192; // Satır sonu hiç gelmezse buffer sınırsız büyümesin

// SIM800C buraya bağlanıp her satırda bir JSON yolluyor.
// Tek araç var, yeni bağlantı gelirse eskisi kopmuş demektir ve kapatılır.
function createTcpServer(io, handleTelemetry, config, device) {
  let activeSocket = null;

  function setOnline(online) {
    device.setOnline(online);
    io.emit('status', { online: device.isOnline() });
  }

  function handleLine(line) {
    let parsed;
    try {
      parsed = JSON.parse(line);
    } catch (e) {
      io.emit('telemetry_error', { message: 'JSON parse hatası', detail: e.message });
      return;
    }
    try {
      handleTelemetry(parsed, 'live');
    } catch (e) {
      io.emit('telemetry_error', { message: e.message });
    }
  }

  const server = net.createServer((socket) => {
    if (activeSocket) activeSocket.destroy();
    activeSocket = socket;
    setOnline(true);

    let buf = '';
    socket.setEncoding('utf8');
    socket.setTimeout(config.tcpIdleTimeoutMs);

    socket.on('data', (chunk) => {
      buf += chunk;
      const lines = buf.split(/\r?\n/);
      buf = lines.pop();
      if (buf.length > MAX_LINE) buf = '';
      for (const line of lines) {
        if (line.trim()) handleLine(line.trim());
      }
    });

    socket.on('timeout', () => socket.destroy());
    socket.on('error', (e) => console.warn('[TCP] Soket hatası:', e.message)); // arkasından close geliyor
    socket.on('close', () => {
      if (activeSocket === socket) {
        activeSocket = null;
        setOnline(false);
      }
    });
  });

  server.on('error', (e) => {
    console.error(`[TCP] ${config.tcpPort} portu açılamadı:`, e.message);
    process.exit(1);
  });
  server.listen(config.tcpPort, () => console.log(`[TCP]  Araç portu: ${config.tcpPort} (satır başına JSON)`));

  return server;
}

module.exports = { createTcpServer };
