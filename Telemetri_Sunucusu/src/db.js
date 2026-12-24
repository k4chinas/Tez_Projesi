const fs = require('fs');
const path = require('path');
const Database = require('better-sqlite3');

const FIELDS = [
  'received_at', 'src', 'lon', 'lat', 'h', 'm', 's', 'alt',
  'gx', 'gy', 'gz', 'ax', 'ay', 'az', 'tmp', 'mx', 'my', 'mz',
  'v', 'i', 'w', 'wh', 'spd', 'bat',
];

function openDatabase(dbPath) {
  fs.mkdirSync(path.dirname(dbPath), { recursive: true });
  const db = new Database(dbPath);
  db.pragma('journal_mode = WAL');
  // src: 'live' araçtan gelen, 'sim' CSV'den oynatılan satır
  db.exec(`
    CREATE TABLE IF NOT EXISTS telemetry (
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      received_at TEXT NOT NULL,
      src TEXT NOT NULL DEFAULT 'live',
      lon REAL NOT NULL, lat REAL NOT NULL,
      h INTEGER NOT NULL, m INTEGER NOT NULL, s INTEGER NOT NULL,
      alt REAL NOT NULL,
      gx REAL NOT NULL, gy REAL NOT NULL, gz REAL NOT NULL,
      ax REAL NOT NULL, ay REAL NOT NULL, az REAL NOT NULL,
      tmp REAL NOT NULL,
      mx REAL NOT NULL, my REAL NOT NULL, mz REAL NOT NULL,
      v REAL NOT NULL, i REAL NOT NULL, w REAL NOT NULL, wh REAL NOT NULL,
      spd REAL NOT NULL, bat REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS idx_telemetry_received_at ON telemetry(received_at);
  `);

  // Eski sürümden kalan veritabanında src sütunu yok
  const columns = db.prepare('PRAGMA table_info(telemetry)').all().map((c) => c.name);
  if (!columns.includes('src')) {
    db.exec("ALTER TABLE telemetry ADD COLUMN src TEXT NOT NULL DEFAULT 'live'");
  }

  const insert = db.prepare(
    `INSERT INTO telemetry (${FIELDS.join(', ')}) VALUES (${FIELDS.map((f) => '@' + f).join(', ')})`
  );

  function insertTelemetry(row) {
    insert.run(row);
  }

  // since/until: ISO zaman, order: 'asc' | 'desc', src: 'live' | 'sim'
  function queryTelemetry(opts = {}) {
    const limit = Math.min(Math.max(Math.trunc(Number(opts.limit)) || 10000, 1), 100000);
    const offset = Math.max(Math.trunc(Number(opts.offset)) || 0, 0);
    const order = opts.order === 'desc' ? 'DESC' : 'ASC';

    const conditions = [];
    const params = [];
    if (opts.since) {
      conditions.push('received_at >= ?');
      params.push(opts.since);
    }
    if (opts.until) {
      conditions.push('received_at <= ?');
      params.push(opts.until);
    }
    if (opts.src) {
      conditions.push('src = ?');
      params.push(opts.src);
    }
    const where = conditions.length ? `WHERE ${conditions.join(' AND ')}` : '';
    return db
      .prepare(`SELECT id, ${FIELDS.join(', ')} FROM telemetry ${where} ORDER BY id ${order} LIMIT ? OFFSET ?`)
      .all(...params, limit, offset);
  }

  // Sadece simülasyon satırlarını siler, araçtan gelen kayıtlara dokunmaz
  function clearSimulation() {
    db.prepare("DELETE FROM telemetry WHERE src = 'sim'").run();
  }

  return { db, insertTelemetry, queryTelemetry, clearSimulation };
}

module.exports = { openDatabase };
