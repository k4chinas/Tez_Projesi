const fs = require('fs');
const path = require('path');

// Kayıtlı CSV'leri araç varmış gibi satır satır oynatır
function createSimulation(io, store, handleTelemetry, simDir) {
  let timer = null;
  let runNo = 0; // kaçıncı başlatma, MATLAB turları buna bakıp sıfırlıyor
  let status = { running: false, file: null, row: 0, total: 0 };

  function listFiles() {
    if (!fs.existsSync(simDir)) return [];
    return fs.readdirSync(simDir).filter((f) => f.toLowerCase().endsWith('.csv')).sort();
  }

  function readRows(file) {
    const lines = fs.readFileSync(path.join(simDir, file), 'utf8').split(/\r?\n/).filter((l) => l.trim());
    if (lines.length < 2) throw new Error('CSV boş');
    const sep = lines[0].includes(';') ? ';' : ',';
    const headers = lines[0].split(sep).map((h) => h.trim());
    return lines.slice(1).map((line) => {
      const vals = line.split(sep);
      return Object.fromEntries(headers.map((h, i) => [h, (vals[i] || '').trim()]));
    });
  }

  function stop(finished = false) {
    clearTimeout(timer);
    timer = null;
    status.running = false;
    io.emit('simulation_status', { ...status, finished });
  }

  // Dosya önce okunuyor, bozuksa çalışan simülasyona ve veritabanına dokunulmuyor
  function start(file, speed) {
    if (!listFiles().includes(file)) {
      const e = new Error('Dosya bulunamadı');
      e.status = 404;
      throw e;
    }
    const rows = readRows(file);
    const interval = Math.max(50, Math.round(1000 / speed)); // 1x = saniyede 1 satır

    if (status.running) stop();
    store.clearSimulation();
    runNo++;
    status = { running: true, file, row: 0, total: rows.length };
    io.emit('simulation_status', { ...status });

    let skipped = 0;
    function playNext() {
      if (status.row >= rows.length) {
        if (skipped) console.warn(`[SIM] ${file}: ${skipped} satır atlandı`);
        stop(true);
        return;
      }
      try {
        handleTelemetry(rows[status.row], 'sim');
      } catch (e) {
        skipped++;
      }
      status.row++;
      if (status.row % 20 === 0) io.emit('simulation_status', { ...status });
      timer = setTimeout(playNext, interval);
    }
    playNext();
    return { total: rows.length, interval };
  }

  return { listFiles, start, stop, getStatus: () => ({ ...status, run: runNo }) };
}

module.exports = { createSimulation };
