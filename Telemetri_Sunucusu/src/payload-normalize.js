// Aynı alan STM32'den (Lon, Saat...), CSV'den (voltage, watt...) ve test araçlarından
// (lon, h...) farklı isimle gelebiliyor. Hepsi burada kısa isme çevriliyor.
const ALIASES = {
  lon: ['lon', 'longitude', 'boylam'],
  lat: ['lat', 'latitude', 'enlem'],
  h: ['h', 'saat'],
  m: ['m', 'dakika'],
  s: ['s', 'saniye'],
  alt: ['alt', 'yukseklik', 'altitude'],
  gx: ['gx'],
  gy: ['gy'],
  gz: ['gz'],
  ax: ['ax'],
  ay: ['ay'],
  az: ['az'],
  tmp: ['tmp', 'sicaklik', 'temp', 'temperature'],
  mx: ['mx'],
  my: ['my'],
  mz: ['mz'],
  v: ['v', 'voltaj', 'voltage'],
  i: ['i', 'akim', 'current'],
  w: ['w', 'watt', 'power'],
  wh: ['wh', 'wattsaat'],
  spd: ['spd', 'hiz', 'speed'],
  bat: ['bat', 'kalan_enerji', 'kalanenerji', 'battery'],
};

function normalizeIncomingPayload(body) {
  if (body === null || typeof body !== 'object' || Array.isArray(body)) {
    throw new Error('Geçersiz gövde');
  }

  // "__Lon__" -> "lon"
  const fields = {};
  for (const [key, value] of Object.entries(body)) {
    fields[key.replace(/^__(.+)__$/, '$1').toLowerCase()] = value;
  }

  const out = {};
  for (const [name, aliases] of Object.entries(ALIASES)) {
    const key = aliases.find((a) => fields[a] !== undefined && fields[a] !== null && fields[a] !== '');
    if (key !== undefined) out[name] = fields[key];
  }

  // CSV kayıtlarında saat tek sütunda: s = "16:48:17"
  const clock = /^(\d{1,2}):(\d{1,2}):(\d{1,2})$/.exec(String(out.s ?? '').trim());
  if (clock) {
    out.h = clock[1];
    out.m = clock[2];
    out.s = clock[3];
  }
  return out;
}

module.exports = { normalizeIncomingPayload };
