#!/usr/bin/env python3
"""
Araç yokken sunucuyu denemek için pistte dönen sahte araç.
Hızı strategy_report.csv'den, konumu public/track.js'deki pistten alır. Ek kütüphane gerekmez.

  python vehicle_telemetry_simulator.py
  python vehicle_telemetry_simulator.py --url http://192.168.1.100:1945 --hizlandir 5
"""
import argparse
import csv
import datetime
import json
import math
import random
import re
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

M_VEH = 110.0            # kg
CRR = 0.004
CDA = 0.14 * 0.30        # m2
ETA = 0.87
P_PARASITIC = 12.0       # W
BATTERY_WH = 500.0


def load_track():
    text = (ROOT / 'public' / 'track.js').read_text(encoding='utf-8')
    points = json.loads('[' + ','.join(re.findall(r'\[\s*[\d.]+\s*,\s*[\d.]+\s*\]', text)) + ']')
    dist = [0.0]
    for a, b in zip(points, points[1:]):
        dy = math.radians(b[0] - a[0])
        dx = math.radians(b[1] - a[1]) * math.cos(math.radians(a[0]))
        dist.append(dist[-1] + 6371000 * math.hypot(dx, dy))
    return points, dist


def load_speed_plan():
    """(metre, km/h) noktaları"""
    with open(ROOT / 'strategy' / 'strategy_report.csv', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    plan = [(float(r['Baslangic_Metresi (m)']), float(r['Giris_Hizi (km/h)'])) for r in rows]
    plan.append((float(rows[-1]['Bitis_Metresi (m)']), float(rows[-1]['Cikis_Hizi (km/h)'])))
    return plan


def interp(x, points):
    for (x0, y0), (x1, y1) in zip(points, points[1:]):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--url', default='http://127.0.0.1:1945')
    ap.add_argument('--hizlandir', type=float, default=1.0, help='simülasyon kaç kat hızlı aksın')
    ap.add_argument('--tur', type=int, default=11)
    args = ap.parse_args()

    points, dist = load_track()
    plan = load_speed_plan()
    length = dist[-1]
    scale = plan[-1][0] / length

    s, wh, lap = 0.0, 0.0, 1
    v = plan[0][1] / 3.6
    temp = 25.0
    dt = 1.0
    print(f'Pist {length:.0f} m, hedef {args.url}. Durdurmak için Ctrl+C')
    while lap <= args.tur:
        v_new = max(interp(s * scale, plan) / 3.6, 2.0)
        accel = max(min((v_new - v) / dt, 0.6), -0.6)
        v += accel * dt
        force = M_VEH * accel + CRR * M_VEH * 9.81 + 0.5 * 1.225 * CDA * v * v
        power = max(force * v, 0.0) / ETA + P_PARASITIC
        wh += power * dt / 3600.0
        bat = max(100.0 * (1.0 - wh / BATTERY_WH), 0.0)
        volt = 42.0 + 0.08 * bat - 0.01 * power
        temp += (25.0 + power * 0.05 - temp) * 0.02

        k = min(range(len(dist)), key=lambda i: abs(dist[i] - s))
        now = datetime.datetime.now()
        packet = {
            'lat': round(points[k][0] + random.gauss(0, 5e-6), 6),
            'lon': round(points[k][1] + random.gauss(0, 5e-6), 6),
            'h': now.hour, 'm': now.minute, 's': now.second, 'alt': 205.0,
            'ax': round(accel, 3), 'ay': 0.0, 'az': 9.81, 'gx': 0.0, 'gy': 0.0, 'gz': 0.0,
            'mx': 0.0, 'my': 0.0, 'mz': 0.0, 'tmp': round(temp, 1),
            'v': round(volt, 2), 'i': round(power / volt, 2), 'w': round(power, 1), 'wh': round(wh, 3),
            'spd': round(v * 3.6, 1), 'bat': round(bat, 1),
        }
        req = urllib.request.Request(args.url.rstrip('/') + '/api/v1/telemetry',
                                     data=json.dumps(packet).encode(),
                                     headers={'Content-Type': 'application/json'})
        try:
            urllib.request.urlopen(req, timeout=2).close()
            print(f"Tur {lap:2d} | {s:5.0f} m | {packet['spd']:4.1f} km/h | {packet['w']:5.1f} W | {wh:5.2f} Wh")
        except OSError as e:
            print(f'Gönderilemedi: {e}')

        s += v * dt
        if s >= length:
            s -= length
            lap += 1
        time.sleep(dt / args.hizlandir)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nDurduruldu')
