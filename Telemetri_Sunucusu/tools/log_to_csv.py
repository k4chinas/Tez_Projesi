#!/usr/bin/env python3
"""
Araçtan alınan txt kayıtlarını sunucunun oynatabildiği CSV'ye çevirir.
Satır biçimi: "t:13:06:2025; s:16:48:17; spd:4; lat:50.529249; ..."

  python log_to_csv.py kayit1.txt kayit2.txt

Çıkan CSV'yi simulation_data klasörüne koyun.
"""
import csv
import sys
from pathlib import Path

COLUMNS = ['t', 's', 'spd', 'lat', 'lon', 'voltage', 'current', 'watt', 'wh', 'id']

# İlk kayıtlarda alanların adı farklıydı
OLD_NAMES = {'h': 'spd', 'x': 'lat', 'y': 'lon', 'jv': 'voltage', 'jc': 'current', 'jw': 'watt', 'jwh': 'wh'}


def parse_line(line):
    row = {}
    for part in line.split(';'):
        key, sep, value = part.partition(':')
        if sep:
            key = key.strip()
            row[OLD_NAMES.get(key, key)] = value.strip()
    return row


def convert(path):
    rows = [parse_line(line) for line in path.read_text(encoding='utf-8').splitlines()]
    good = [r for r in rows if r.get('lat') and r.get('lon')]
    out = path.with_suffix('.csv')
    with open(out, 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction='ignore', restval='')
        w.writeheader()
        w.writerows(good)
    print(f'{out.name}: {len(good)} satır, {len(rows) - len(good)} satır atlandı')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    for name in sys.argv[1:]:
        convert(Path(name))
