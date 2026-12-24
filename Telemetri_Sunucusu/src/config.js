const path = require('path');
require('dotenv').config({ path: path.join(__dirname, '..', '.env') });

const root = path.join(__dirname, '..');

function int(name, fallback) {
  const n = parseInt(process.env[name], 10);
  return Number.isFinite(n) ? n : fallback;
}

// path.resolve mutlak yolu olduğu gibi bırakır, göreceli yolu proje klasörüne ekler
function dir(name, fallback) {
  return path.resolve(root, process.env[name] || fallback);
}

module.exports = {
  httpPort: int('HTTP_PORT', 1945),
  tcpPort: int('TCP_PORT', 8001),
  tcpIdleTimeoutMs: int('TCP_IDLE_TIMEOUT_MS', 35000),
  dbPath: dir('DB_PATH', 'data/telemetry.db'),
  publicDir: dir('PUBLIC_DIR', 'public'),
  simDir: dir('SIM_DIR', 'simulation_data'),
  strategyFile: dir('STRATEGY_FILE', 'strategy/strategy_report.csv'),
};
