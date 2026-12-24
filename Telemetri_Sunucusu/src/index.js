const http = require('http');
const express = require('express');
const { Server } = require('socket.io');
const config = require('./config');
const device = require('./device-state');
const { openDatabase } = require('./db');
const { createTelemetryHandler } = require('./telemetry');
const { createSimulation } = require('./simulation');
const { setupRoutes } = require('./http-server');
const { createTcpServer } = require('./tcp-server');

const store = openDatabase(config.dbPath);
const app = express();
const server = http.createServer(app);
const io = new Server(server);

const handleTelemetry = createTelemetryHandler(io, store, device);
const simulation = createSimulation(io, store, handleTelemetry, config.simDir);
setupRoutes(app, { config, io, store, device, simulation, handleTelemetry });

io.on('connection', (socket) => {
  socket.emit('status', { online: device.isOnline() });
  socket.emit('simulation_status', simulation.getStatus());
});

const tcpServer = createTcpServer(io, handleTelemetry, config, device);

server.on('error', (e) => {
  console.error(`[HTTP] ${config.httpPort} portu açılamadı:`, e.message);
  process.exit(1);
});
server.listen(config.httpPort, () => {
  console.log(`[HTTP] Arayüz: http://localhost:${config.httpPort}`);
});

function shutdown() {
  simulation.stop();
  tcpServer.close();
  io.close();
  store.db.close();
  process.exit(0);
}

process.on('SIGINT', shutdown);
process.on('SIGTERM', shutdown);
