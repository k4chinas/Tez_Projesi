"""
DP ile optimal surusu bulur, sabit hizli surusle karsilastirir.
    python optimal_strategy.py [--dummy]
Cikti: dp_solution.mat, dp_optimal_strategy.png
"""
import os
import sys
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.io import savemat
from dp_config import (
    M_VEH, DS, ETA_MOTOR, P_PARASITIC, P_FC_MAX, V_GRID_KMH, V0_KMH, T_MAX, PENALTY,
    resistance, vehicle_step, make_result, print_result,
)
from track_loader import load_track
from dp_solver import DPSolver

OUT = os.path.dirname(os.path.abspath(__file__))


def constant_speed_lap(track, v_const_kmh, p_max=300.0):
    """
    Referans surus: V0'dan hizlan, sabit hizda git, sonda gazi kes.
    Karsilastirma adil olsun diye DP gibi V0 ile baslayip V0 ile bitiyor.
    """
    # Buradan itibaren suzulursek bitise V0 ile variriz dedigimiz hiz
    v_coast = np.zeros(track.N + 1)
    v_coast[-1] = V0_KMH / 3.6
    for s in range(track.N - 1, -1, -1):
        f = resistance(v_coast[s + 1], track.grade_pct[s])
        v_coast[s] = np.sqrt(max(v_coast[s + 1] ** 2 + 2 * f / M_VEH * DS, 0.25))

    v = V0_KMH / 3.6
    rows = []
    for s in range(track.N):
        v_limit = track.v_max_ms[min(s + 1, track.N - 1)]
        target = min(v_const_kmh / 3.6, v_limit)
        if v >= v_coast[s] and s > track.N // 2:
            p_fc = P_PARASITIC
        else:
            force = M_VEH * (target ** 2 - v ** 2) / (2 * DS) + resistance(v, track.grade_pct[s])
            p_fc = np.clip(force * 0.5 * (v + target) / ETA_MOTOR + P_PARASITIC, P_PARASITIC, p_max)
        v_next, dt, h2 = vehicle_step(v, p_fc, track.grade_pct[s])
        rows.append((v, p_fc, h2, dt))
        v = min(v_next, v_limit)
    return make_result(track.s, *zip(*rows))


def baseline_simulation(track):
    """Tur suresi T_MAX olan sabit hizi arar"""
    lo, hi = 10.0, 35.0
    for _ in range(25):
        mid = 0.5 * (lo + hi)
        if constant_speed_lap(track, mid)['T_total'] > T_MAX:
            lo = mid
        else:
            hi = mid
    return constant_speed_lap(track, hi), hi


def plot_results(track, dp, base, J):
    s = track.s
    saving = (1 - dp['H2_total_L'] / base['H2_total_L']) * 100
    fig, ax = plt.subplots(3, 2, figsize=(18, 14))
    fig.suptitle('Shell Eco-marathon 2025 - DP ile Optimal Strateji', fontsize=15)

    a = ax[0, 0]
    a.fill_between(s, 0, track.v_max_ms * 3.6, alpha=0.15, color='gray', label='v_max')
    a.plot(s, base['v_kmh'], 'b--', lw=1, label='Sabit hiz')
    a.plot(s, dp['v_kmh'], 'r-', lw=1.3, label='DP')
    a.set(title='Hiz', ylabel='km/h', ylim=(0, 40))

    a = ax[0, 1]
    a.fill_between(s, 0, dp['P_fc'], alpha=0.5, color='crimson', step='post', label='DP')
    a.plot(s, base['P_fc'], 'b--', lw=0.9, label='Sabit hiz')
    a.axhline(P_PARASITIC, color='gray', ls=':', label=f'Parazitik {P_PARASITIC:.0f} W')
    a.set(title='Yakit pili gucu', ylabel='W', ylim=(0, P_FC_MAX))

    a = ax[1, 0]
    a.plot(s, base['h2_cumulative'], 'b--', label=f"Sabit hiz {base['H2_total_L']:.3f} L")
    a.plot(s, dp['h2_cumulative'], 'r-', label=f"DP {dp['H2_total_L']:.3f} L (%{saving:.1f} az)")
    a.set(title='Toplam H2', ylabel='L')

    a = ax[1, 1]
    J_plot = np.where(J[:track.N] > PENALTY / 2, np.nan, J[:track.N]).T
    im = a.imshow(J_plot, aspect='auto', origin='lower', extent=[0, track.N, 0, V_GRID_KMH[-1]])
    fig.colorbar(im, ax=a, label='H2 + lambda * sure')
    a.set(title='DP kalan maliyet tablosu', ylabel='km/h')

    a = ax[2, 0]
    a.fill_between(s, 0, 40, where=dp['mode'] > 0.5, step='post', color='#FF4444', alpha=0.5, label='Gaz')
    a.fill_between(s, 0, 40, where=dp['mode'] <= 0.5, step='post', color='#4488FF', alpha=0.5, label='Suzulme')
    a.plot(s, dp['v_kmh'], 'k-', lw=1)
    a.set(title='Gaz / suzulme bolgeleri', ylabel='km/h', ylim=(0, 40))

    a = ax[2, 1]
    a.plot(s, track.elevation, 'k-', label='Rakim')
    a.set(title='Rakim ve egim', ylabel='m')
    a2 = a.twinx()
    a2.fill_between(s, 0, track.grade_pct, alpha=0.2, color='brown')
    a2.set_ylabel('Egim (%)')

    for a in ax.flat:
        a.set_xlabel('Mesafe (m)')
        if a is not ax[1, 1]:
            a.grid(True, alpha=0.3)
            a.legend(fontsize=8)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(os.path.join(OUT, 'dp_optimal_strategy.png'), dpi=200)
    plt.close(fig)


def save_results(track, dp, base, lam):
    col = lambda a: np.asarray(a).reshape(-1, 1)
    savemat(os.path.join(OUT, 'dp_solution.mat'), {
        's': col(track.s),
        'v_dp_kmh': col(dp['v_kmh']), 'v_dp_ms': col(dp['v_ms']), 'P_fc_dp': col(dp['P_fc']),
        'h2_cum_dp': col(dp['h2_cumulative']), 'mode_dp': col(dp['mode']), 'dt_dp': col(dp['dt']),
        'v_base_kmh': col(base['v_kmh']), 'P_fc_base': col(base['P_fc']),
        'h2_cum_base': col(base['h2_cumulative']),
        'T_dp': dp['T_total'], 'T_base': base['T_total'],
        'H2_dp': dp['H2_total_L'], 'H2_base': base['H2_total_L'],
        'lambda_opt': lam, 'T_max': T_MAX,
        'grade': col(track.grade_pct), 'v_max_kmh': col(track.v_max_ms * 3.6),
        'elevation': col(track.elevation),
    }, do_compression=True)


def main():
    track = load_track(use_real='--dummy' not in sys.argv)
    solver = DPSolver(track)
    dp, lam = solver.solve()
    base, v_const = baseline_simulation(track)
    print_result('Sabit hiz', base)
    print(f"  Sabit hiz {v_const:.1f} km/h, DP'nin kazanci "
          f"%{(1 - dp['H2_total_L'] / base['H2_total_L']) * 100:.1f}")

    plot_results(track, dp, base, solver.J)
    save_results(track, dp, base, lam)
    print("dp_solution.mat ve dp_optimal_strategy.png kaydedildi")


if __name__ == '__main__':
    main()
