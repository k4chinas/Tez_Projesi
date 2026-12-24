// Alan -> virgülden sonraki basamak sayısı
const DECIMALS = {
  lon: 6, lat: 6, h: 0, m: 0, s: 0, alt: 1,
  gx: 4, gy: 4, gz: 4, ax: 4, ay: 4, az: 4, tmp: 1,
  mx: 4, my: 4, mz: 4,
  v: 2, i: 2, w: 2, wh: 2, spd: 1, bat: 1,
};

const REQUIRED_ANY = ['lat', 'lon', 'spd', 'v', 'i', 'w', 'wh'];

// Eksik sensör alanları 0 yazılır (CSV'de gyro/manyetometre yok), hiç işe yarar alan yoksa hata verir
function validateTelemetry(raw) {
  if (!REQUIRED_ANY.some((k) => raw[k] !== undefined)) {
    throw new Error('Kullanılabilir telemetri alanı yok');
  }

  const out = {};
  for (const [name, decimals] of Object.entries(DECIMALS)) {
    const n = parseFloat(raw[name]);
    out[name] = Number.isFinite(n) ? roundTo(n, decimals) : 0;
  }
  if (Math.abs(out.lat) > 90 || Math.abs(out.lon) > 180) {
    throw new Error(`Konum hatalı: ${out.lat}, ${out.lon}`);
  }
  return out;
}

function roundTo(n, decimals) {
  const f = 10 ** decimals;
  return Math.round(n * f) / f;
}

module.exports = { validateTelemetry };
