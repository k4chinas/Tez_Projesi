"""
Gaz ve suzulme bolgelerini rakim, hiz ve pist haritasi uzerinde gosterir.
    python plot_strategy_map.py [rl_result.mat | distill_result.mat]
Cikti: strategy_map.png
"""
import os
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from matplotlib.colors import ListedColormap
from scipy.io import loadmat
from track_loader import load_track

OUT = os.path.dirname(os.path.abspath(__file__))
CMAP = ListedColormap(['#2ca02c', '#d62728'])   # suzulme yesil, gaz kirmizi


def colored_line(ax, x, y, mode, lw):
    pts = np.array([x, y]).T.reshape(-1, 1, 2)
    lc = LineCollection(np.concatenate([pts[:-1], pts[1:]], axis=1), cmap=CMAP,
                        norm=plt.Normalize(0, 1), linewidth=lw)
    lc.set_array(mode[:-1])
    ax.add_collection(lc)
    ax.autoscale()


def main():
    name = sys.argv[1] if len(sys.argv) > 1 else 'rl_result.mat'
    res = {k: v.flatten() for k, v in loadmat(os.path.join(OUT, name)).items() if not k.startswith('__')}
    track = load_track()
    s, mode, n = res['s'], res['mode'], len(res['s'])

    fig, ax = plt.subplots(3, 1, figsize=(14, 17))
    fig.suptitle('Shell Eco-marathon 2025 - Strateji Haritasi', fontsize=16)

    colored_line(ax[0], s, track.elevation[:n], mode, 5)
    ax[0].plot([], [], color='#d62728', lw=4, label='Gaz')
    ax[0].plot([], [], color='#2ca02c', lw=4, label='Suzulme')
    ax[0].set(title='Rakim', xlabel='Mesafe (m)', ylabel='m')

    ax[1].fill_between(s, 0, track.v_max_ms[:n] * 3.6, color='gray', alpha=0.15, label='Hiz siniri')
    dp_path = os.path.join(OUT, 'dp_solution.mat')
    if os.path.exists(dp_path):
        dp = loadmat(dp_path)
        ax[1].plot(dp['s'].flatten(), dp['v_dp_kmh'].flatten(), 'b--', lw=1.2, alpha=0.7, label='DP')
    colored_line(ax[1], s, res['v_kmh'], mode, 3)
    ax[1].set(title='Hiz', xlabel='Mesafe (m)', ylabel='km/h', ylim=(0, 40))

    if track.x is not None:
        x, y = track.x[:n] - track.x[0], track.y[:n] - track.y[0]
        colored_line(ax[2], x, y, mode, 5)
        ax[2].plot(x[0], y[0], 'k^', ms=10, label='Baslangic / bitis')
        ax[2].set_aspect('equal')
    ax[2].set(title='Pist', xlabel='x (m)', ylabel='y (m)')

    for a in ax:
        a.grid(True, alpha=0.3)
        a.legend(fontsize=9)
    fig.tight_layout(rect=[0, 0, 1, 0.98])
    fig.savefig(os.path.join(OUT, 'strategy_map.png'), dpi=200)
    print("strategy_map.png kaydedildi")


if __name__ == '__main__':
    main()
