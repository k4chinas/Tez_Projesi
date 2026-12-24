# MATLAB

**Türkçe** · [English](#english)

Önce `Telemetri_Sunucusu` çalışıyor olmalı.

**Veri okuma**

```matlab
server = start_data("server", 5, "http://127.0.0.1:1945", "loop");  % 5 saniyede bir yenile
hiz = server.speed;      % son değer
T = server.data;         % tüm tablo
server.stop()
```

Kaydedilmiş veriden okumak için önce `websave("kayit.json", "http://127.0.0.1:1945/api/v1/telemetry")`,
sonra `start_data("json", [], "kayit.json")`. Kısa bir örnek `demo_hiz_uyari.m` içinde.

**Yarış stratejisi**

```matlab
t = MATLAB_Strategy_Integration("http://127.0.0.1:1945");
stop(t); delete(t);
```

Aracın GPS konumundan turdaki yerini bulur, o noktanın hedef hız ve enerjisini sunucuya yollar.
Arayüzde yarış sayfasında görünür. Tur başına enerji (`TUR_WH`) dosyanın başında.
`Tez_Strateji` klasöründeki `track_data.mat` ve `rl_result.mat` dosyalarını kullanır.

## English

`Telemetri_Sunucusu` must be running first.

**Reading data**

```matlab
server = start_data("server", 5, "http://127.0.0.1:1945", "loop");  % refresh every 5 seconds
speed = server.speed;    % last value
T = server.data;         % whole table
server.stop()
```

To read from saved data, first run `websave("kayit.json", "http://127.0.0.1:1945/api/v1/telemetry")`, then
`start_data("json", [], "kayit.json")`. There is a short example in `demo_hiz_uyari.m`.

**Race strategy**

```matlab
t = MATLAB_Strategy_Integration("http://127.0.0.1:1945");
stop(t); delete(t);
```

Finds the position on the lap from the GPS and sends the target speed and energy of that point to the
server. They appear on the race page. The energy per lap (`TUR_WH`) is at the top of the file. It uses
`track_data.mat` and `rl_result.mat` from the `Tez_Strateji` folder.
