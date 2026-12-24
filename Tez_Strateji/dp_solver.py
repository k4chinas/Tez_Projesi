"""
Dinamik programlama ile en az H2 harcayan surus.
Durum (konum, hiz), kontrol yakit pili gucu. Tur suresi kisiti Lagrange carpani (lambda) ile
maliyete ekleniyor, uygun lambda ikili arama ile bulunuyor.
"""
import time
import numpy as np
from dp_config import (
    V_GRID_MS, V_GRID_KMH, N_V, DV_KMH, V_MIN_CALC, P_FC_LEVELS,
    T_MAX, T_TOL, LAMBDA_MAX_ITER, V0_KMH, PENALTY,
    vehicle_step, make_result, print_result,
)


def grid_index(v_ms):
    """Hizin izgaradaki yeri: alt indeks ve bir sonrakine olan oran"""
    pos = np.clip(np.asarray(v_ms) * 3.6 / DV_KMH, 0, N_V - 1)
    lo = np.minimum(pos.astype(int), N_V - 2)
    return lo, pos - lo


class DPSolver:
    def __init__(self, track, v0_kmh=V0_KMH):
        self.track = track
        self.N = track.N
        self.v0_kmh = v0_kmh
        self.J = np.zeros((self.N + 1, N_V))                 # kalan maliyet
        self.policy = np.zeros((self.N, N_V), dtype=int)     # P_FC_LEVELS indeksi

        # Gecisler lambda'ya bagli degil, bir kere hesaplamak yetiyor.
        # Sinirin ustundeki hizlarda fren yapilip v_max'a inildigi kabul edildi.
        v_max = track.v_max_ms[:, None]
        v = np.minimum(V_GRID_MS[None, :], v_max)[:, :, None]
        self.v_limit_next = np.append(track.v_max_ms[1:], track.v_max_ms[-1])
        v_next, self.dt, self.h2 = vehicle_step(v, P_FC_LEVELS, track.grade_pct[:, None, None])
        self.stall = v_next <= V_MIN_CALC
        self.lo, self.frac = grid_index(np.minimum(v_next, self.v_limit_next[:, None, None]))

    def _backward(self, lam):
        """Bellman: pistin sonundan basina dogru, adim maliyeti H2 + lambda * dt"""
        # Tur sonunda hiz V0'in altinda kalirsa sonraki tur ayni sekilde kosulamaz
        self.J[self.N] = np.maximum(self.v0_kmh - V_GRID_KMH, 0) * 10.0
        stage = self.h2 + lam * self.dt + self.stall * PENALTY
        for s in range(self.N - 1, -1, -1):
            nxt = self.J[s + 1]
            cost = stage[s] + (1 - self.frac[s]) * nxt[self.lo[s]] + self.frac[s] * nxt[self.lo[s] + 1]
            self.policy[s] = np.argmin(cost, axis=1)
            self.J[s] = np.min(cost, axis=1)

    def _forward(self, lam):
        """Bulunan maliyet tablosuyla turu bastan sona kosar"""
        v = self.v0_kmh / 3.6
        v_arr, p_arr, h2_arr, dt_arr = [], [], [], []
        for s in range(self.N):
            v = min(v, self.track.v_max_ms[s])
            # Izgaradaki en yakin hizin kararini almak yerine gercek hizla karsilastiriliyor
            v_next, dt, h2 = vehicle_step(v, P_FC_LEVELS, self.track.grade_pct[s])
            v_next = np.minimum(v_next, self.v_limit_next[s])
            lo, frac = grid_index(v_next)
            nxt = self.J[s + 1]
            u = int(np.argmin(h2 + lam * dt + (1 - frac) * nxt[lo] + frac * nxt[lo + 1]))
            v_arr.append(v)
            p_arr.append(P_FC_LEVELS[u])
            h2_arr.append(h2[u])
            dt_arr.append(dt[u])
            v = v_next[u]
        return make_result(self.track.s, v_arr, p_arr, h2_arr, dt_arr)

    def _try(self, lam):
        self._backward(lam)
        res = self._forward(lam)
        print(f"    lambda = {lam:.6f}  T = {res['T_total']:.1f} s  H2 = {res['H2_total_L']:.4f} L")
        return res

    def solve(self):
        """Doner: (sonuc, lambda). self.J ve self.policy de secilen lambda'ya aittir."""
        start = time.time()
        print(f"  DP: {self.N} x {N_V} durum, {len(P_FC_LEVELS)} guc seviyesi, T_max = {T_MAX:.0f} s")

        best, best_lam = self._try(0.0), 0.0
        if best['T_total'] > T_MAX:
            # Once sureyi tutturan bir ust sinir bul
            lo, hi = 0.0, 0.001
            best, best_lam = self._try(hi), hi
            while best['T_total'] > T_MAX:
                if hi > 10:
                    raise RuntimeError(f"T_max = {T_MAX} s bu arac ile tutmuyor")
                lo, hi = hi, hi * 4
                best, best_lam = self._try(hi), hi

            # Sure kisitini saglayan en kucuk lambda, en az H2 demek
            for _ in range(LAMBDA_MAX_ITER):
                if best['T_total'] > T_MAX - T_TOL or hi - lo < 1e-7:
                    break
                mid = 0.5 * (lo + hi)
                res = self._try(mid)
                if res['T_total'] > T_MAX:
                    lo = mid
                else:
                    hi, best, best_lam = mid, res, mid
            self._backward(best_lam)

        print(f"  Cozum suresi {time.time() - start:.1f} s, lambda = {best_lam:.6f}")
        print_result('DP', best)
        return best, best_lam
