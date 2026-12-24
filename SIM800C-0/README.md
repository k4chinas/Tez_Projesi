# SIM800C-0

**Türkçe** · [English](#english)

GPS ve MPU9250 verisini SIM800C GSM modülü ile saniyede bir internetteki telemetri sunucusuna yollar.
Paket tek satır JSON, bağlantı TCP. Sunucu: [Telemetri_Sunucusu](../Telemetri_Sunucusu).

| Modül | STM32F407VG |
|---|---|
| SIM800C RXD / TXD | PC10 (UART4_TX) / PA1 (UART4_RX) |
| SIM800C PWRKEY | PA0 |
| GPS RX / TX | PB10 (USART3_TX) / PB11 (USART3_RX) |
| MPU9250 SCL / SDA | PB6 / PB7 (I2C1) |

**Çalıştırmadan önce** `main.c` başındaki değerleri değiştirin:

- `SERVER_IP`, `SERVER_PORT`: kendi sunucunuz. Adres dışarıdan erişilebilir olmalı.
- `APN`: SIM kartın operatörüne göre.
- `TELEMETRI_TEST` 1 yapılırsa sensörler olmadan sahte veri gönderir, hattı denemek için kullanışlı.

SIM800C anlık olarak 2 A'e kadar akım çekebiliyor, beslemesi kuvvetli olmalı. SIM kartta PIN kapalı olmalı.

## English

Sends GPS and MPU9250 data to a telemetry server on the internet once a second through a SIM800C GSM
module. Each packet is one line of JSON over TCP. The server is
[Telemetri_Sunucusu](../Telemetri_Sunucusu). The wiring table above applies.

**Before running,** change the values at the top of `main.c`:

- `SERVER_IP`, `SERVER_PORT`: your own server, reachable from the internet.
- `APN`: depends on the operator of the SIM card.
- `TELEMETRI_TEST` set to 1 sends fake data without sensors, handy for testing the link.

The SIM800C can draw up to 2 A for short moments, so it needs a strong supply. Disable the SIM card PIN.
