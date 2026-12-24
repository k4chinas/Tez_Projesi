# Telemetri Sunucusu

**Türkçe** · [English](#english)

SIM800C'den gelen JSON satırlarını TCP ile alır, SQLite'a yazar ve tarayıcıda canlı gösterir.

```
npm install
npm start
```

| Port | Ne için |
|---|---|
| TCP 8001 | Araç. Her satır bir JSON: `{"lat":50.52,"lon":18.09,"spd":25,...}` |
| HTTP 1945 | Arayüz ve API, `http://localhost:1945` |

Portları değiştirmek için `.env.example` dosyasını `.env` olarak kopyalayın.
Sunucuda parola yok, internete açacaksanız 1945 portuna sadece kendi adresinizden izin verin.

## Araç olmadan denemek

- Arayüzdeki **Simülasyon** düğmesi `simulation_data` içindeki yarış kayıtlarını oynatır.
- `python tools/vehicle_telemetry_simulator.py` pistte dönen sahte bir araç gönderir.
- `python tools/log_to_csv.py kayit.txt` araçtan alınan txt kaydını oynatılabilir CSV'ye çevirir.
- `python tools/fetch_telemetry.py --out veri.csv` kayıtları sunucudan indirir.

Simülasyon satırları veritabanında `src = "sim"` olarak durur. Yeni simülasyon sadece bunları siler,
araçtan gelen (`live`) kayıtlara dokunmaz.

## API

| Adres | Açıklama |
|---|---|
| `GET /api/v1/status` | Veri akıyor mu, simülasyon mu araç mı |
| `GET /api/v1/telemetry` | Kayıtlar. `since`, `until`, `limit`, `offset`, `order=desc`, `src=live\|sim` |
| `POST /api/v1/telemetry` | HTTP ile tek kayıt gönderme |
| `GET / POST /api/v1/strategy` | MATLAB'ın hesapladığı hedefler |
| `GET /strategy/strategy_report.csv` | Gaz / süzülme tablosu |

`strategy/strategy_report.csv`, `Tez_Strateji/generate_strategy_report.py` çıktısının kopyasıdır.

## English

Receives the JSON lines of the SIM800C over TCP, stores them in SQLite and shows them live in the browser.

```
npm install
npm start
```

| Port | Used for |
|---|---|
| TCP 8001 | The car. Each line is one JSON: `{"lat":50.52,"lon":18.09,"spd":25,...}` |
| HTTP 1945 | Web page and API, `http://localhost:1945` |

To change the ports, copy `.env.example` to `.env`. The server has no password. If you open it to the
internet, allow port 1945 only from your own address.

**Trying it without the car**

- The **Simülasyon** button on the page plays the race recordings in `simulation_data`.
- `python tools/vehicle_telemetry_simulator.py` sends data of a fake car going around the track.
- `python tools/log_to_csv.py kayit.txt` turns a txt log of the car into a CSV that can be played.
- `python tools/fetch_telemetry.py --out veri.csv` downloads the records from the server.

Simulation rows are stored with `src = "sim"`. A new simulation deletes only those, never the records of the
car (`live`).

**API**

| Address | Description |
|---|---|
| `GET /api/v1/status` | Is data coming in, from the simulation or the car |
| `GET /api/v1/telemetry` | Records. `since`, `until`, `limit`, `offset`, `order=desc`, `src=live\|sim` |
| `POST /api/v1/telemetry` | Send one record over HTTP |
| `GET / POST /api/v1/strategy` | Targets calculated by MATLAB |
| `GET /strategy/strategy_report.csv` | Throttle / coast table |

`strategy/strategy_report.csv` is a copy of the output of `Tez_Strateji/generate_strategy_report.py`.
