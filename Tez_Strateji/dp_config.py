"""
Arac, yakit pili ve DP ayarlari.
Butun scriptler sabitleri ve fizik adimini buradan alir, boylece sonuclar karsilastirilabilir.
"""
import numpy as np

# --- Arac ---
M_VEH = 110.0        # kg, surucu dahil
CRR = 0.004          # yuvarlanma direnci
CD = 0.14
A_FRONT = 0.30       # m2
RHO_AIR = 1.225      # kg/m3
G = 9.81
ETA_MOTOR = 0.87
P_PARASITIC = 12.0   # W, kartlar + fan. Arac suzulurken de cekiliyor
V_MIN_CALC = 0.5     # m/s, bunun altini "durdu" sayiyoruz

# --- Pist ve DP izgarasi ---
S_MAX = 1320         # m
DS = 1.0             # m
V_MAX_KMH = 35.0
DV_KMH = 0.1
V_GRID_KMH = np.round(np.arange(0, V_MAX_KMH + DV_KMH / 2, DV_KMH), 3)
V_GRID_MS = V_GRID_KMH / 3.6
N_V = len(V_GRID_KMH)

# --- Kontrol: yakit pilinin toplam gucu ---
# En dusuk seviye suzulme, yakit pili sadece parazitik yuku besliyor
P_FC_MAX = 500.0
P_FC_LEVELS = np.array([P_PARASITIC, 50, 100, 150, 200, 250, 300, 350, 400, 450, 500], dtype=float)

# --- Zaman kisiti ---
T_MAX = 216.0        # s, 40 dk / 11.1 tur
T_TOL = 1.0          # s, tur suresi T_MAX'a bu kadar yaklasinca lambda aramasi biter
LAMBDA_MAX_ITER = 40
V0_KMH = 10.0        # Tura giris hizi. Turun sonunda da en az bu hiz kalmali
PENALTY = 1e6

# --- Yakit pili polarizasyon egrisi ---
I_DATA = np.array([0, 5, 10, 15, 20, 25, 30, 35, 40, 42], dtype=float)
V_DATA = np.array([22.8, 18.5, 17.0, 16.2, 15.5, 15.0, 14.7, 14.4, 13.5, 12.0])
H2_COEFF = 0.186     # L/dk / A

# Guc 40 A'dan sonra dusuyor (40 A: 540 W, 42 A: 504 W). Gucten akima donerken
# egrinin sadece tepeye kadar olan kismi kullanilabilir.
_I = np.linspace(0, 40, 801)
_P = _I * np.interp(_I, I_DATA, V_DATA)


def fc_current(p_fc):
    """Yakit pili gucu (W) -> akim (A)"""
    return np.interp(p_fc, _P, _I)


def fc_h2_flow(p_fc):
    """Yakit pili gucu (W) -> H2 debisi (L/dk)"""
    return fc_current(p_fc) * H2_COEFF


def resistance(v, grade_pct, crr=CRR, cd=CD):
    """Yuvarlanma + hava + egim direnci (N)"""
    theta = np.arctan(np.asarray(grade_pct) / 100.0)
    return (crr * M_VEH * G * np.cos(theta)
            + 0.5 * RHO_AIR * cd * A_FRONT * np.square(v)
            + M_VEH * G * np.sin(theta))


def vehicle_step(v, p_fc, grade_pct, crr=CRR, cd=CD):
    """
    Araci DS kadar ilerletir. Diziler ile de calisir.
    v: m/s, p_fc: yakit pilinin toplam gucu (W)
    Doner: sonraki hiz (m/s), gecen sure (s), H2 (L)
    """
    v = np.maximum(v, V_MIN_CALC)
    p_wheel = np.maximum(np.asarray(p_fc) - P_PARASITIC, 0.0) * ETA_MOTOR
    f_resist = resistance(v, grade_pct, crr, cd)

    # F = P / v ve v adim icinde degisiyor, ortalama hizla birkac kez tekrarlamak yetiyor
    v_mean = v
    for _ in range(3):
        v_sq = v ** 2 + 2.0 * (p_wheel / v_mean - f_resist) / M_VEH * DS
        v_next = np.sqrt(np.maximum(v_sq, V_MIN_CALC ** 2))
        v_mean = 0.5 * (v + v_next)

    dt = DS / v_mean
    return v_next, dt, fc_h2_flow(p_fc) * dt / 60.0


def make_result(s, v_ms, p_fc, h2, dt):
    """Butun simulasyonlarin ortak sonuc sozlugu"""
    v_ms, p_fc, h2, dt = (np.asarray(a, dtype=float) for a in (v_ms, p_fc, h2, dt))
    return {
        's': np.asarray(s, dtype=float),
        'v_ms': v_ms,
        'v_kmh': v_ms * 3.6,
        'P_fc': p_fc,
        'h2_per_step': h2,
        'h2_cumulative': np.cumsum(h2),
        'dt': dt,
        'T_total': float(np.sum(dt)),
        'H2_total_L': float(np.sum(h2)),
        'mode': (p_fc > P_PARASITIC + 1.0).astype(float),  # 1 = gaz, 0 = suzulme
    }


def print_result(name, res):
    gram = res['H2_total_L'] * 2.016 / 22.4
    print(f"  {name:<14} T = {res['T_total']:6.1f} s | H2 = {res['H2_total_L']:.4f} L ({gram:.3f} g) | "
          f"gaz orani = %{np.mean(res['mode']) * 100:.1f} | cikis hizi = {res['v_kmh'][-1]:.1f} km/h")
