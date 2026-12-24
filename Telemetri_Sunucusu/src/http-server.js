const express = require('express');
const fs = require('fs');

function setupRoutes(app, { config, io, store, device, simulation, handleTelemetry }) {
  app.use(express.json({ limit: '48kb' }));

  // --- DURUM ---
  // MATLAB bunu saniyede bir soruyor, active true ise strateji hesaplıyor
  function sendStatus(req, res) {
    const sim = simulation.getStatus();
    const online = device.isOnline();
    res.json({ ok: true, active: sim.running || online, running: sim.running, online, run: sim.run });
  }
  app.get('/api/v1/status', sendStatus);
  app.get('/api/v1/simulation/status', sendStatus);

  // --- SİMÜLASYON ---
  app.get('/api/v1/simulation/files', (req, res) => {
    try {
      res.json({ ok: true, files: simulation.listFiles() });
    } catch (e) {
      res.status(500).json({ ok: false, error: e.message });
    }
  });

  app.post('/api/v1/simulation/start', (req, res) => {
    const { file } = req.body || {};
    const speed = Number((req.body || {}).speed ?? 1);
    if (!file || !(speed > 0)) {
      res.status(400).json({ ok: false, error: 'file ve pozitif speed gerekli' });
      return;
    }
    try {
      res.json({ ok: true, ...simulation.start(String(file), speed) });
    } catch (e) {
      res.status(e.status || 400).json({ ok: false, error: e.message });
    }
  });

  app.post('/api/v1/simulation/stop', (req, res) => {
    simulation.stop();
    res.json({ ok: true });
  });

  // --- TELEMETRİ ---
  function queryTelemetry(req, res) {
    try {
      const { since, until, limit, offset, order, src } = req.query;
      const rows = store.queryTelemetry({ since, until, limit, offset, order, src });
      res.json({ ok: true, count: rows.length, rows });
    } catch (e) {
      res.status(400).json({ ok: false, error: e.message });
    }
  }
  app.get('/api/telemetry', queryTelemetry);
  app.get('/api/v1/telemetry', queryTelemetry);

  app.post('/api/v1/telemetry', (req, res) => {
    try {
      handleTelemetry(req.body, 'live');
      res.json({ ok: true });
    } catch (e) {
      res.status(400).json({ ok: false, error: e.message });
    }
  });

  // --- STRATEJİ (MATLAB'dan gelir) ---
  let lastStrategy = null;

  app.post('/api/v1/strategy', (req, res) => {
    lastStrategy = req.body;
    io.emit('strategy', lastStrategy);
    res.json({ ok: true });
  });

  app.get('/api/v1/strategy', (req, res) => {
    res.json({ ok: lastStrategy !== null, data: lastStrategy });
  });

  app.get('/strategy/strategy_report.csv', (req, res) => {
    if (fs.existsSync(config.strategyFile)) {
      res.sendFile(config.strategyFile);
    } else {
      res.status(404).send('strategy_report.csv yok');
    }
  });

  app.use(express.static(config.publicDir));
}

module.exports = { setupRoutes };
