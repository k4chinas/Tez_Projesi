// Araçtan en son ne zaman veri geldi ve TCP soketi açık mı
const LIVE_TIMEOUT_MS = 60000;

let tcpOnline = false;
let lastLiveMs = 0;

module.exports = {
  setOnline(b) {
    tcpOnline = Boolean(b);
  },
  touch() {
    lastLiveMs = Date.now();
  },
  isOnline() {
    return tcpOnline || Date.now() - lastLiveMs < LIVE_TIMEOUT_MS;
  },
};
