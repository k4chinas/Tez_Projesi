// --- DURUM ---
const CONNECTION_TIMEOUT = 60000; // 60 sn veri gelmezse Offline
const MAX_CHART_POINTS = 30;
const EARTH_R = 6371000;

let isRecording = false;
let isPaused = false;
let recordedRows = [];
let lastDataTime = 0;

// Kart adı -> telemetri alanı, birim ve renk
const METRICS = {
    speed: { field: 'spd', label: 'Hız (km/h)', color: '#ef4444' },
    volt: { field: 'v', label: 'Voltaj (V)', color: '#eab308' },
    curr: { field: 'i', label: 'Akım (A)', color: '#3b82f6' },
    power: { field: 'w', label: 'Güç (W)', color: '#a855f7' },
    energy: { field: 'wh', label: 'Enerji (Wh)', color: '#06b6d4' },
    batt: { field: 'bat', label: 'Batarya (%)', color: '#22c55e' },
};

const $ = (id) => document.getElementById(id);

// --- İLK KURULUM ---
document.addEventListener('DOMContentLoaded', () => {
    setupDashboardMap();
    setupCharts();
    setupTheme();
    setupRecording();
    setupSimulation();
    setupRacePage();
    setupSocket();
    fetchLatestTelemetry();

    setInterval(() => {
        if (lastDataTime > 0 && Date.now() - lastDataTime > CONNECTION_TIMEOUT) setOnline(false);
    }, 1000);
});

function setupSocket() {
    const socket = io();

    socket.on('status', ({ online }) => {
        if (online) lastDataTime = Date.now();
        setOnline(online);
    });

    socket.on('telemetry', (data) => {
        lastDataTime = Date.now();
        setOnline(true);
        showLastTime(data.received_at);
        updateDashboard(data);
        recordRow(data);
        race.onTelemetry(data);
    });

    socket.on('strategy', (data) => race.onStrategy(data));
    socket.on('simulation_status', (data) => showSimulationStatus(data));
    socket.on('telemetry_error', ({ message, detail }) => console.warn('[Telemetri]', message, detail || ''));
    socket.on('disconnect', () => setOnline(false));
}

// Sayfa açılınca ekran boş kalmasın diye son kaydı gösterir. Eski kayıt olabilir, o yüzden Online yapmaz.
async function fetchLatestTelemetry() {
    try {
        const res = await fetch('/api/v1/telemetry?limit=1&order=desc');
        const data = await res.json();
        if (data.ok && data.rows.length > 0 && lastDataTime === 0) {
            updateDashboard(data.rows[0]);
            showLastTime(data.rows[0].received_at);
        }
    } catch (e) {
        console.warn('Son kayıt alınamadı:', e.message);
    }
}

function setOnline(online) {
    $('connection-status').className = `status-badge ${online ? 'online' : 'offline'}`;
    $('conn-text').textContent = online ? 'Online' : 'Offline';
}

function showLastTime(iso) {
    const t = new Date(iso);
    $('last-time').textContent = `${t.toLocaleTimeString()} | ${t.toLocaleDateString()}`;
}

// --- ANA SAYFA ---
const charts = {};
const chartData = { time: [] };
let dashboardMap, dashboardMarker;
let lastPos = null;

function updateDashboard(data) {
    chartData.time.push(new Date().toLocaleTimeString());
    if (chartData.time.length > MAX_CHART_POINTS) chartData.time.shift();

    for (const [name, { field }] of Object.entries(METRICS)) {
        const value = data[field] || 0;
        const list = chartData[name];
        list.push(value);
        if (list.length > MAX_CHART_POINTS) list.shift();

        $(`${name}-val`).textContent = value;
        $(`${name}-avg`).textContent = (list.reduce((a, b) => a + b, 0) / list.length).toFixed(1);
        charts[name].update();
    }

    $('mpu-temp').textContent = (data.tmp || 0).toFixed(1);
    for (const axis of ['gx', 'gy', 'gz', 'ax', 'ay', 'az', 'mx', 'my', 'mz']) {
        $(`${axis}-val`).textContent = (data[axis] || 0).toFixed(2);
    }

    if (data.lat && data.lon) { // 0,0 -> GPS henüz konum bulamamış
        const pos = [data.lat, data.lon];
        $('lat-val').textContent = data.lat.toFixed(6);
        $('lon-val').textContent = data.lon.toFixed(6);
        $('alt-val').textContent = (data.alt || 0).toFixed(1);
        rotateArrow('map-arrow', bearing(lastPos, pos));
        dashboardMarker.setLatLng(pos);
        dashboardMap.panTo(pos);
        lastPos = pos;
    }
}

function setupDashboardMap() {
    dashboardMap = L.map('map').setView(PIST[0], 16);
    const satellite = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}', {
        maxZoom: 19, attribution: 'Esri World Imagery',
    });
    const street = L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        maxZoom: 19, attribution: '&copy; OpenStreetMap',
    });
    satellite.addTo(dashboardMap);
    dashboardMarker = L.marker(PIST[0], { icon: arrowIcon('map-arrow', 'red') }).addTo(dashboardMap);

    $('btn-map-toggle').addEventListener('click', () => {
        const isSatellite = dashboardMap.hasLayer(satellite);
        dashboardMap.removeLayer(isSatellite ? satellite : street);
        (isSatellite ? street : satellite).addTo(dashboardMap);
    });
}

function setupCharts() {
    Chart.defaults.color = '#a1a1aa';
    Chart.defaults.font.family = 'monospace';

    for (const [name, { label, color }] of Object.entries(METRICS)) {
        chartData[name] = [];
        charts[name] = new Chart($(`chart-${name}`), {
            type: 'line',
            data: {
                labels: chartData.time,
                datasets: [{
                    label, data: chartData[name], borderColor: color, backgroundColor: color + '33',
                    borderWidth: 2, fill: true, tension: 0.4,
                }],
            },
            options: {
                responsive: true,
                maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: { x: { display: false }, y: { grid: { color: '#27272a' } } },
                animation: false,
            },
        });
    }

    document.querySelectorAll('.metric-card').forEach((card) => {
        card.addEventListener('click', () => {
            const expanded = card.classList.toggle('expanded');
            card.style.borderBottomColor = expanded ? 'transparent' : card.dataset.color;
        });
    });
}

function setupTheme() {
    const btn = $('theme-toggle');
    btn.addEventListener('click', () => {
        const html = document.documentElement;
        const dark = html.getAttribute('data-theme') !== 'dark';
        html.setAttribute('data-theme', dark ? 'dark' : 'light');
        btn.textContent = dark ? '☀️' : '🌙';
        Chart.defaults.color = dark ? '#a1a1aa' : '#52525b';
        Object.values(charts).forEach((c) => c.update());
    });
}

// --- KONUM HESAPLARI ---
function arrowIcon(id, color) {
    return L.divIcon({
        className: 'custom-div-icon',
        html: `<div id="${id}" style="font-size:24px; color:${color}; text-shadow:0 0 5px white;">➤</div>`,
        iconSize: [24, 24],
        iconAnchor: [12, 12],
    });
}

// Ok karakteri sağa (doğuya) baktığı için 90 derece çıkarılıyor
function rotateArrow(id, angle) {
    const arrow = $(id);
    if (arrow && angle !== null) arrow.style.transform = `rotate(${angle - 90}deg)`;
}

// Kuzeyden saat yönünde açı, araç yerinden oynamadıysa null
function bearing(from, to) {
    if (!from || distance(from, to) < 0.5) return null;
    const dy = to[0] - from[0];
    const dx = Math.cos(from[0] * Math.PI / 180) * (to[1] - from[1]);
    return (90 - Math.atan2(dy, dx) * 180 / Math.PI + 360) % 360;
}

// İki GPS noktası arası metre (haversine)
function distance(p1, p2) {
    const rad = Math.PI / 180;
    const dLat = (p2[0] - p1[0]) * rad;
    const dLon = (p2[1] - p1[1]) * rad;
    const a = Math.sin(dLat / 2) ** 2 + Math.cos(p1[0] * rad) * Math.cos(p2[0] * rad) * Math.sin(dLon / 2) ** 2;
    return EARTH_R * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

// --- KAYIT ---
function setupRecording() {
    const show = (id) => ['btn-start-record', 'recording-active', 'recording-paused']
        .forEach((x) => $(x).classList.toggle('hidden', x !== id));

    $('btn-start-record').addEventListener('click', () => {
        isRecording = true;
        isPaused = false;
        recordedRows = [];
        $('record-count').textContent = '0 satır';
        show('recording-active');
    });
    $('btn-pause-record').addEventListener('click', () => {
        isPaused = true;
        show('recording-paused');
    });
    $('btn-resume-record').addEventListener('click', () => {
        isPaused = false;
        show('recording-active');
    });
    $('btn-finish-record').addEventListener('click', () => {
        isRecording = false;
        show('btn-start-record');
        downloadCSV();
    });
}

function recordRow(data) {
    if (!isRecording || isPaused) return;
    recordedRows.push(data);
    $('record-count').textContent = `${recordedRows.length} satır`;
}

function downloadCSV() {
    if (recordedRows.length === 0) {
        alert('Kaydedilecek veri yok.');
        return;
    }
    const headers = Object.keys(recordedRows[0]);
    const lines = recordedRows.map((row) => headers.map((h) => row[h] ?? '').join(','));
    const url = URL.createObjectURL(new Blob([[headers.join(','), ...lines].join('\n')], { type: 'text/csv' }));
    const a = document.createElement('a');
    a.href = url;
    a.download = `telemetri_kayit_${new Date().toISOString().slice(0, 19).replace(/[T:]/g, '-')}.csv`;
    a.click();
    URL.revokeObjectURL(url);
}

// --- SİMÜLASYON PENCERESİ ---
function setupSimulation() {
    const modal = $('sim-modal');
    const list = $('sim-file-list');
    let selectedFile = null;
    let selectedSpeed = 1;

    const message = (text) => {
        list.innerHTML = '<div class="sim-message"></div>';
        list.firstChild.textContent = text;
    };

    document.querySelectorAll('.sim-speed-btn').forEach((btn) => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.sim-speed-btn').forEach((b) => b.classList.toggle('active-speed', b === btn));
            selectedSpeed = parseFloat(btn.dataset.speed);
        });
    });

    $('sim-open-btn').addEventListener('click', async () => {
        modal.style.display = 'flex';
        message('Yükleniyor...');
        try {
            const { files } = await (await fetch('/api/v1/simulation/files')).json();
            if (!files || files.length === 0) {
                message('simulation_data klasöründe CSV yok.');
                return;
            }
            list.innerHTML = '';
            files.forEach((name) => {
                const item = document.createElement('div');
                item.className = 'sim-file';
                item.classList.toggle('selected', name === selectedFile);
                item.textContent = name;
                item.addEventListener('click', () => {
                    list.querySelectorAll('.sim-file').forEach((x) => x.classList.toggle('selected', x === item));
                    selectedFile = name;
                });
                list.appendChild(item);
            });
        } catch (e) {
            message('Sunucuya bağlanılamadı.');
        }
    });

    $('sim-modal-close').addEventListener('click', () => { modal.style.display = 'none'; });
    modal.addEventListener('click', (e) => { if (e.target === modal) modal.style.display = 'none'; });

    $('sim-start-btn').addEventListener('click', async () => {
        if (!selectedFile) {
            alert('Önce listeden bir dosya seç.');
            return;
        }
        try {
            const res = await fetch('/api/v1/simulation/start', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ file: selectedFile, speed: selectedSpeed }),
            });
            const data = await res.json();
            if (!data.ok) alert('Hata: ' + data.error);
        } catch (e) {
            alert('Simülasyon başlatılamadı: ' + e.message);
        }
    });
    $('sim-stop-btn').addEventListener('click', () => fetch('/api/v1/simulation/stop', { method: 'POST' }));
}

// Düğmelerin hali sunucudan gelen durumla değişiyor, sayfa yenilense de doğru kalıyor
function showSimulationStatus({ running, row, total, finished }) {
    $('sim-start-btn').classList.toggle('hidden', running);
    $('sim-stop-btn').classList.toggle('hidden', !running);
    $('sim-open-btn').classList.toggle('running', running);
    $('sim-open-btn').textContent = running ? '■ Simülasyon' : '▶ Simülasyon';

    const pct = total > 0 ? Math.round((row / total) * 100) : 0;
    $('sim-progress-area').style.display = running || finished ? 'block' : 'none';
    $('sim-progress-bar').style.width = `${pct}%`;
    $('sim-progress-pct').textContent = `${pct}%`;
    $('sim-progress-label').textContent = finished ? 'Tamamlandı' : `Oynatılıyor (${row} / ${total} satır)`;
}

// --- RACE STRATEGY SAYFASI (?page=race) ---
const race = {
    active: false,
    source: localStorage.getItem('raceDataSource') || 'sim', // 'sim' | 'live'
    focus: localStorage.getItem('strategyFocus') !== 'false',
    segments: [], // strategy_report.csv satırları
    map: null,
    marker: null,
    lines: [],
    pos: null,
    trackDist: [0], // PIST noktalarının başlangıca uzaklığı (m)
    lapDist: 0, // aracın turdaki yeri (m)
    target: { speed: null, wh: null },
    timer: { total: 0, lap: 0, lapNo: 0, id: null },

    onTelemetry(d) {
        if (!this.active || (d.src || 'live') !== this.source) return;
        this.showValues(d.spd || 0, d.wh || 0);
        if (d.lat && d.lon) this.move([d.lat, d.lon]);
    },

    onStrategy(d) {
        // Hedefler ana sayfadaki kartlarda da görünüyor
        if (d.targetSpeed !== undefined) $('target-spd-val').textContent = `Hedef: ${Number(d.targetSpeed).toFixed(1)}`;
        if (d.targetWh !== undefined) $('target-wh-val').textContent = `Hedef: ${Number(d.targetWh).toFixed(2)}`;
        if (!this.active) return;

        if (d.targetSpeed !== undefined) {
            this.target.speed = Number(d.targetSpeed);
            $('strat-speed-target').textContent = this.target.speed.toFixed(1);
        }
        if (d.targetWh !== undefined) {
            this.target.wh = Number(d.targetWh);
            $('strat-wh-target').textContent = this.target.wh.toFixed(2);
        }
        if (d.speed !== undefined && d.wh !== undefined) this.showValues(Number(d.speed), Number(d.wh));
        if (d.lap) this.showLap(d.lap);
    },

    showValues(speed, wh) {
        const setColor = (el, color) => { el.className = color; };

        // 0.5 km/h'den küçük farkta ok sürekli değişmesin
        const diff = this.target.speed === null ? 0 : speed - this.target.speed;
        const [color, icon] = diff < -0.5 ? ['text-yellow', '↑'] : diff > 0.5 ? ['text-red', '↓'] : ['text-green', '-'];
        $('strat-speed-val').textContent = speed.toFixed(1);
        setColor($('strat-speed-val'), color);
        $('strat-speed-icon').textContent = icon;
        setColor($('strat-speed-icon'), `dir-icon ${color}`);

        const over = this.target.wh !== null && wh > this.target.wh;
        $('strat-wh-val').textContent = wh.toFixed(2);
        setColor($('strat-wh-val'), this.target.wh === null ? 'text-white' : over ? 'text-red' : 'text-green');

        // Wh -> litre H2: alt ısıl değer 33.32 Wh/g, yakıt pili verimi %50 kabul, 11.12 L/g (0 C, 1 atm)
        $('strat-h2-val').textContent = ((wh / (33.32 * 0.5)) * 11.12).toFixed(2);
        setColor($('strat-h2-val'), over ? 'text-red' : 'text-white');
    },

    move(pos) {
        rotateArrow('race-map-arrow', bearing(this.pos, pos));
        this.marker.setLatLng(pos);
        this.pos = pos;

        // Adım adım toplamak GPS gürültüsünü biriktiriyor, onun yerine pistteki en yakın nokta alınıyor
        let nearest = 0;
        let best = Infinity;
        PIST.forEach((p, i) => {
            const d = distance(p, pos);
            if (d < best) {
                best = d;
                nearest = i;
            }
        });
        if (best < 50) this.lapDist = this.trackDist[nearest] * this.scale();
        this.highlight();
    },

    // Strateji tablosu ile harita uzunluğu birkaç metre farklı olabiliyor
    scale() {
        return this.trackLength() / this.trackDist[this.trackDist.length - 1];
    },

    trackLength() {
        return this.segments.length ? this.segments[this.segments.length - 1].end : 0;
    },

    segmentAt(dist) {
        const i = this.segments.findIndex((s) => dist >= s.start && dist < s.end);
        return i >= 0 ? i : this.segments.length - 1;
    },

    highlight() {
        if (this.segments.length === 0) return;
        const active = this.segmentAt(this.lapDist);
        document.querySelectorAll('#strategy-table-body tr').forEach((tr, i) => {
            tr.classList.toggle('row-active', this.focus && i === active);
            if (this.focus && i === active) {
                const box = tr.closest('.table-scroll');
                box.scrollTo({ top: tr.offsetTop - box.clientHeight / 2 + tr.clientHeight / 2, behavior: 'smooth' });
            }
        });
    },

    // --- Harita ---
    initMap() {
        this.map = L.map('race-map', {
            zoomControl: false, scrollWheelZoom: false, doubleClickZoom: false,
            touchZoom: false, boxZoom: false, keyboard: false, dragging: false,
        }).fitBounds(L.latLngBounds(PIST), { padding: [8, 8], maxZoom: 17 });
        L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
            maxZoom: 19, attribution: '&copy; OpenStreetMap',
        }).addTo(this.map);
        L.polyline(PIST, { color: '#888', weight: 18 }).addTo(this.map);
        L.polyline(PIST, { color: '#555', weight: 14 }).addTo(this.map);
        this.marker = L.marker(PIST[0], { icon: arrowIcon('race-map-arrow', 'black') }).addTo(this.map);
        for (let i = 1; i < PIST.length; i++) {
            this.trackDist.push(this.trackDist[i - 1] + distance(PIST[i - 1], PIST[i]));
        }
    },

    // Pisti stratejiye göre boyar (kırmızı gaz, mavi süzülme) ve çeyrek turların zamanını yazar
    drawStrategy() {
        this.lines.forEach((l) => this.map.removeLayer(l));
        this.lines = [];

        const dist = this.trackDist.map((d) => d * this.scale());
        const segOf = dist.map((d) => this.segmentAt(d));

        let start = 0;
        for (let i = 1; i < PIST.length; i++) {
            if (segOf[i] === segOf[start] && i < PIST.length - 1) continue;
            const color = this.segments[segOf[start]].burn ? '#ef4444' : '#3b82f6';
            this.lines.push(L.polyline(PIST.slice(start, i + 1), { color, weight: 14 }).addTo(this.map));
            start = i;
        }
        this.lines.push(L.polyline(PIST, { color: '#fff', weight: 1.5, opacity: 0.4, dashArray: '8 10' }).addTo(this.map));

        for (const ratio of [0.25, 0.5, 0.75]) {
            const d = this.trackLength() * ratio;
            const s = this.segments[this.segmentAt(d)];
            const sec = s.time - s.duration * (s.end - d) / (s.end - s.start);
            const label = `${Math.floor(sec / 60)}:${String(Math.floor(sec % 60)).padStart(2, '0')}`;
            const icon = L.divIcon({
                className: 'custom-time-marker',
                html: `<div class="time-marker-wrapper"><div class="time-marker-dot"></div><div class="time-marker-label">${label}</div></div>`,
                iconSize: [12, 12],
                iconAnchor: [6, 6],
            });
            const point = PIST[dist.findIndex((x) => x >= d)];
            this.lines.push(L.marker(point, { icon }).addTo(this.map));
        }
    },

    // --- Strateji tablosu ---
    async loadStrategy() {
        const body = $('strategy-table-body');
        try {
            const res = await fetch('/strategy/strategy_report.csv');
            if (!res.ok) throw new Error('strategy_report.csv sunucuda yok');
            const lines = (await res.text()).split(/\r?\n/).filter((l) => l.trim());
            const sep = lines[0].includes(';') ? ';' : ',';
            const rows = lines.map((l) => l.split(sep).map((v) => v.trim()));
            const headers = rows.shift();
            const col = (name) => headers.findIndex((h) => h.startsWith(name));

            this.segments = rows.map((r) => ({
                start: parseFloat(r[col('Baslangic_Metresi')]),
                end: parseFloat(r[col('Bitis_Metresi')]),
                duration: parseFloat(r[col('Gecen_Sure')]),
                time: parseFloat(r[col('Toplam_Sure')]),
                burn: /GAZLA|BURN/i.test(r[col('Eylem')]),
            }));

            const head = document.createElement('tr');
            headers.forEach((h) => { head.appendChild(document.createElement('th')).textContent = h; });
            $('strategy-table-head').replaceChildren(head);
            body.replaceChildren(...rows.map((r, i) => {
                const tr = document.createElement('tr');
                r.forEach((v, c) => {
                    const td = tr.appendChild(document.createElement('td'));
                    td.textContent = v;
                    if (c === col('Eylem')) td.className = this.segments[i].burn ? 'eylem-gaz' : 'eylem-suzul';
                });
                return tr;
            }));
            this.drawStrategy();
            this.map.invalidateSize(); // tablo dolunca harita kutusunun genişliği değişiyor
            this.map.fitBounds(L.latLngBounds(PIST), { padding: [8, 8], maxZoom: 17 });
        } catch (e) {
            console.warn('Strateji okunamadı:', e.message);
            body.innerHTML = '<tr><td class="sim-message"></td></tr>';
            body.querySelector('td').textContent = `Strateji okunamadı: ${e.message}`;
        }
    },

    // --- Tur sayacı ---
    showLap(text) { // "3/11"
        const t = this.timer;
        const lapNo = parseInt(text, 10);
        $('lap-val').textContent = text;
        if (!(lapNo > 0) || lapNo === t.lapNo) return;

        // Tur numarası geri düştüyse yeni bir koşu başlamıştır
        if (t.lapNo === 0 || lapNo < t.lapNo) t.total = Date.now();
        t.lap = Date.now();
        t.lapNo = lapNo;
        localStorage.setItem('raceTimer', JSON.stringify({ total: t.total, lap: t.lap, lapNo, text }));
        this.runTimer();
    },

    runTimer() {
        clearInterval(this.timer.id);
        this.timer.id = setInterval(() => {
            $('total-time-val').textContent = formatTime(Date.now() - this.timer.total);
            $('lap-time-val').textContent = formatTime(Date.now() - this.timer.lap);
        }, 50);
    },

    resetTimer() {
        clearInterval(this.timer.id);
        this.timer = { total: 0, lap: 0, lapNo: 0, id: null };
        localStorage.removeItem('raceTimer');
        $('total-time-val').textContent = '00:00.00';
        $('lap-time-val').textContent = '00:00.00';
        $('lap-val').textContent = '--/--';
    },
};

function formatTime(ms) {
    const pad = (n) => String(Math.floor(n)).padStart(2, '0');
    return `${pad(ms / 60000)}:${pad((ms / 1000) % 60)}.${pad((ms % 1000) / 10)}`;
}

function setupRacePage() {
    race.active = new URLSearchParams(location.search).get('page') === 'race';
    const home = () => { location.href = location.pathname; };

    $('race-strategy-btn').addEventListener('click', () => {
        if (race.active) home();
        else window.open(`${location.pathname}?page=race`, '_blank');
    });
    if (!race.active) return;

    $('race-strategy-panel').classList.remove('hidden');
    $('dashboard-page').classList.add('hidden');
    $('lap-counter-container').classList.remove('hidden');
    $('race-strategy-btn').textContent = 'Anasayfa';
    $('page-heading').textContent = 'Race Strategy';
    document.title = 'Race Strategy - Telemetri';
    document.addEventListener('keydown', (e) => { if (e.key === 'Escape') home(); });

    const showFocus = () => {
        $('focus-toggle-btn').textContent = `Odak: ${race.focus ? 'AÇIK' : 'KAPALI'}`;
        $('focus-toggle-btn').style.opacity = race.focus ? '1' : '0.5';
    };
    $('focus-toggle-btn').addEventListener('click', () => {
        race.focus = !race.focus;
        localStorage.setItem('strategyFocus', race.focus);
        showFocus();
        race.highlight();
    });
    showFocus();

    const showSource = () => {
        const live = race.source === 'live';
        $('data-source-toggle').textContent = `Veri Kaynağı: ${live ? 'Araç' : 'Simülasyon'}`;
        $('data-source-toggle').className = `btn ${live ? 'source-live' : 'source-sim'}`;
    };
    $('data-source-toggle').addEventListener('click', () => {
        race.source = race.source === 'live' ? 'sim' : 'live';
        localStorage.setItem('raceDataSource', race.source);
        race.pos = null;
        showSource();
    });
    showSource();

    $('btn-reset-timer').addEventListener('click', () => {
        if (confirm('Sayaç ve tur bilgisi sıfırlansın mı?')) race.resetTimer();
    });
    const saved = JSON.parse(localStorage.getItem('raceTimer') || 'null');
    if (saved) {
        const { text, ...times } = saved;
        Object.assign(race.timer, times);
        if (text) $('lap-val').textContent = text;
        race.runTimer();
    }

    race.initMap();
    race.loadStrategy();
}
