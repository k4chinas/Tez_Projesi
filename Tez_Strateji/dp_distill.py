"""
DP politikasini kucuk bir sinir agina (MLP) ogretir.
DP guc seviyeleri arasinda surekli gidip geliyor, ag bunu yumusatiyor ve STM32'ye sigacak
boyutta kaliyor.
    python dp_distill.py
Cikti: distilled_controller.pth, distill_result.mat, distilled_vs_dp.png
"""
import os
import numpy as np
import torch
import torch.nn as nn
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.io import savemat
from dp_config import (
    V_GRID_MS, V_MAX_KMH, V0_KMH, T_MAX, P_FC_LEVELS, P_FC_MAX, P_PARASITIC,
    vehicle_step, make_result, print_result,
)
from track_loader import load_track
from dp_solver import DPSolver

OUT = os.path.dirname(os.path.abspath(__file__))
LOOKAHEAD = 10      # m, agin gordugu ilerideki egim
P_OFF = 25.0        # W, agin istedigi guc bunun altindaysa motor kapatilir


class DistilledController(nn.Module):
    """Girdi: konum, hiz, egim, ilerideki egim (hepsi olceklenmis). Cikti: yakit pili gucu (W)"""

    def __init__(self, hidden=128):
        super().__init__()
        self.net = nn.Sequential(
            nn.Linear(4, hidden), nn.ReLU(),
            nn.Linear(hidden, hidden), nn.ReLU(),
            nn.Linear(hidden, 64), nn.ReLU(),
            nn.Linear(64, 1), nn.Sigmoid(),
        )

    def forward(self, x):
        return self.net(x) * P_FC_MAX


def features(track, s, v_ms):
    """Egitimde ve simulasyonda ayni girdiler kullanilsin diye tek yerde"""
    ahead = np.minimum(np.asarray(s) + LOOKAHEAD, track.N - 1)
    return np.stack([
        np.asarray(s) / track.N,
        np.asarray(v_ms) * 3.6 / V_MAX_KMH,
        track.grade_pct[s] / 5.0,
        track.grade_pct[ahead] / 5.0,
    ], axis=-1).astype(np.float32)


def training_data(solver, track):
    """Politika tablosundan ornekler. 0.5 km/h aralik yetiyor."""
    s, vi = np.meshgrid(np.arange(track.N), np.arange(0, len(V_GRID_MS), 5), indexing='ij')
    s, vi = s.ravel(), vi.ravel()
    ok = (V_GRID_MS[vi] > 5 / 3.6) & (V_GRID_MS[vi] <= track.v_max_ms[s])
    s, vi = s[ok], vi[ok]
    return features(track, s, V_GRID_MS[vi]), P_FC_LEVELS[solver.policy[s, vi]].astype(np.float32)[:, None]


def train(x, y, epochs=200, batch=2048):
    print(f"  Egitim: {len(x)} ornek, {epochs} epoch")
    x, y = torch.from_numpy(x), torch.from_numpy(y)
    model = DistilledController()
    opt = torch.optim.Adam(model.parameters(), lr=2e-3)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs)
    loss_fn = nn.MSELoss()
    for epoch in range(1, epochs + 1):
        total = 0.0
        for idx in torch.randperm(len(x)).split(batch):
            opt.zero_grad()
            loss = loss_fn(model(x[idx]) / P_FC_MAX, y[idx] / P_FC_MAX)
            loss.backward()
            opt.step()
            total += loss.item() * len(idx)
        sched.step()
        if epoch % 50 == 0:
            print(f"    epoch {epoch}: RMSE {np.sqrt(total / len(x)) * P_FC_MAX:.1f} W")
    return model.eval()


def simulate(model, track, scale=1.0):
    """Agi tur boyunca kontrolcu olarak kullanir. scale: tur suresini ayarlayan carpan"""
    v = V0_KMH / 3.6
    rows = []
    for s in range(track.N):
        with torch.no_grad():
            p_fc = model(torch.from_numpy(features(track, s, v))).item()
        p_fc = min(P_PARASITIC + (p_fc - P_PARASITIC) * scale, P_FC_MAX)
        if p_fc < P_OFF:
            p_fc = P_PARASITIC
        v_next, dt, h2 = vehicle_step(v, p_fc, track.grade_pct[s])
        rows.append((v, p_fc, h2, dt))
        v = min(v_next, track.v_max_ms[min(s + 1, track.N - 1)])
    return make_result(track.s, *zip(*rows))


def calibrate(model, track):
    """T_MAX'i saglayan en kucuk carpan"""
    for scale in np.arange(0.90, 1.60, 0.01):
        res = simulate(model, track, scale)
        if res['T_total'] <= T_MAX:
            return res, scale
    raise RuntimeError("Ag bu carpanlarla T_MAX'i tutturamadi")


def plot_comparison(track, dp, net):
    fig, ax = plt.subplots(3, 1, figsize=(15, 12), sharex=True)
    fig.suptitle('DP ve ondan ogrenen MLP', fontsize=15)
    ax[0].fill_between(track.s, 0, track.v_max_ms * 3.6, alpha=0.12, color='gray', label='v_max')
    for res, c, name in ((dp, 'b', 'DP'), (net, 'r', 'MLP')):
        ax[0].plot(res['s'], res['v_kmh'], c, lw=1.2, label=f"{name} ({res['T_total']:.1f} s)")
        ax[1].plot(res['s'], res['P_fc'], c, lw=1.0, alpha=0.7, label=name)
        ax[2].plot(res['s'], res['h2_cumulative'], c, label=f"{name} ({res['H2_total_L']:.4f} L)")
    ax[0].set(ylabel='Hiz (km/h)', ylim=(0, 40))
    ax[1].set(ylabel='Yakit pili gucu (W)')
    ax[2].set(ylabel='Toplam H2 (L)', xlabel='Mesafe (m)')
    for a in ax:
        a.legend(fontsize=9)
        a.grid(True, alpha=0.3)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(os.path.join(OUT, 'distilled_vs_dp.png'), dpi=200)
    plt.close(fig)


def main():
    torch.manual_seed(0)
    track = load_track()
    solver = DPSolver(track)
    dp, _ = solver.solve()

    model = train(*training_data(solver, track))
    net, scale = calibrate(model, track)
    print_result('MLP', net)
    n_param = sum(p.numel() for p in model.parameters())
    print(f"  Carpan {scale:.2f}, DP'ye gore H2 farki %{(net['H2_total_L'] / dp['H2_total_L'] - 1) * 100:+.1f}, "
          f"{n_param} parametre (~{n_param * 4 / 1024:.0f} KB flash)")

    torch.save(model.state_dict(), os.path.join(OUT, 'distilled_controller.pth'))
    savemat(os.path.join(OUT, 'distill_result.mat'), net, do_compression=True)
    plot_comparison(track, dp, net)
    print("distilled_controller.pth, distill_result.mat ve distilled_vs_dp.png kaydedildi")


if __name__ == '__main__':
    main()
