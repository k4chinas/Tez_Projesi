"""
Simulasyon sonucundan surucu icin gaz / suzulme tablosu cikarir.
    python generate_strategy_report.py [rl_result.mat | distill_result.mat]
Cikti: strategy_report.csv (telemetri sunucusu ve MATLAB bunu okuyor), strategy_report.md
"""
import os
import sys
import numpy as np
import pandas as pd
from scipy.io import loadmat

OUT = os.path.dirname(os.path.abspath(__file__))


def zones(s, v_kmh, mode, dt):
    """Eylemin degistigi yerlerden bolgelere ayirir"""
    s_end = s[-1] + (s[1] - s[0])
    edges = np.concatenate([[0], np.flatnonzero(np.diff(mode)) + 1, [len(s)]])
    t = np.concatenate([[0], np.cumsum(dt)])
    rows = []
    for a, b in zip(edges[:-1], edges[1:]):
        end = s[b] if b < len(s) else s_end
        rows.append({
            'Baslangic_Metresi (m)': round(s[a]),
            'Bitis_Metresi (m)': round(end),
            'Mesafe (m)': round(end - s[a]),
            'Eylem': 'GAZLA (Burn)' if mode[a] else 'SUZUL (Coast)',
            'Giris_Hizi (km/h)': round(v_kmh[a], 1),
            'Cikis_Hizi (km/h)': round(v_kmh[min(b, len(s) - 1)], 1),
            'Gecen_Sure (s)': round(t[b] - t[a], 1),
            'Toplam_Sure (s)': round(t[b], 1),
        })
    return pd.DataFrame(rows)


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else 'rl_result.mat'
    mat = loadmat(os.path.join(OUT, name))
    df = zones(*(mat[k].flatten() for k in ('s', 'v_kmh', 'mode', 'dt')))

    df.to_csv(os.path.join(OUT, 'strategy_report.csv'), index=False, lineterminator='\n')
    with open(os.path.join(OUT, 'strategy_report.md'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('| ' + ' | '.join(c.replace('_', ' ') for c in df.columns) + ' |\n')
        f.write('|' + '---|' * len(df.columns) + '\n')
        for row in df.astype(str).values:
            f.write('| ' + ' | '.join(row) + ' |\n')
    print(df.to_string(index=False))
    print(f"\n{name} dosyasindan {len(df)} bolge cikarildi")


if __name__ == '__main__':
    main()
