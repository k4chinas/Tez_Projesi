# Yakıt Pilli Araç: Telemetri ve Sürüş Stratejisi

**Türkçe** · [English](#english)

Shell Eco-marathon aracı için yapılan tez çalışmasının kodları. Araçtan gelen telemetri kaydediliyor,
pist ve araç modelinden az yakıt harcayan hız profili çıkarılıyor.

| Klasör | İçerik |
|---|---|
| `Tez_Strateji` | Pist analizi, yakıt pili modeli, DP / MLP / PPO ile sürüş stratejisi (Python, MATLAB) |
| `SIM800C-0` | Araçtaki kartın kodu (STM32F407VG): GPS ve MPU9250 verisini SIM800C ile sunucuya yollar |
| `Telemetri_Sunucusu` | Araçtan gelen veriyi kaydeden ve canlı gösteren Node.js sunucusu |
| `Matlab` | Sunucudan veri okuma ve yarış sırasında hedef hız hesabı |

Klasörler birbirinin dosyalarını kullandığı için yan yana durmalı: `Matlab`, `Tez_Strateji` içindeki
`.mat` dosyalarını okuyor. Sunucudaki `strategy_report.csv` de `Tez_Strateji` çıktısının kopyası.

## Sıra

1. `Tez_Strateji`: pist ve araç modeli, sonra strateji (adımlar klasörün README'sinde)
2. `Telemetri_Sunucusu`: `npm install`, `npm start`
3. `SIM800C-0`: STM32CubeIDE ile açılır. `main.c` başındaki `SERVER_IP` ve `APN` değiştirilip karta yüklenir
4. `Matlab`: sunucu açıkken `start_data.m` veya `demo_hiz_uyari.m`

Aracın diğer STM32 projeleri ayrı depoda: [STM32_Projects](https://github.com/k4chinas/STM32_Projects).
Oradaki `AKS_GSM` de bu sunucuya veri yollar.

## English

Code of a thesis project for a Shell Eco-marathon fuel cell car. Telemetry from the car is recorded, and a
speed profile that uses little hydrogen is calculated from a track model and a vehicle model.

| Folder | Content |
|---|---|
| `Tez_Strateji` | Track analysis, fuel cell model, driving strategy with DP / MLP / PPO (Python, MATLAB) |
| `SIM800C-0` | Firmware of the board in the car (STM32F407VG): sends GPS and MPU9250 data to the server over GSM |
| `Telemetri_Sunucusu` | Node.js server that stores the data and shows it live |
| `Matlab` | Reads data from the server and calculates the target speed during a race |

Keep the folders next to each other, they use each other's files: `Matlab` reads the `.mat` files in
`Tez_Strateji`, and `strategy_report.csv` in the server is a copy of the `Tez_Strateji` output.

**Order**

1. `Tez_Strateji`: track and vehicle model, then the strategy (steps are in the README of the folder)
2. `Telemetri_Sunucusu`: `npm install`, `npm start`
3. `SIM800C-0`: open with STM32CubeIDE, change `SERVER_IP` and `APN` at the top of `main.c`, flash the board
4. `Matlab`: `start_data.m` or `demo_hiz_uyari.m` while the server is running

The other STM32 projects of the car are in [STM32_Projects](https://github.com/k4chinas/STM32_Projects).
`AKS_GSM` there sends data to this server too.
