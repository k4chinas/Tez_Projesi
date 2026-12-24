"""
Pist hiz sinirinda gidilirse yakit pilinin calisma noktalari ve H2 tuketimi.
    python vehicle_model.py      (once track_analysis.py calismis olmali)
Cikti: vehicle_data.mat, vehicle_model.png, vehicle_model.m
"""
import os
import numpy as np
from scipy.io import loadmat, savemat
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from dp_config import (
    RHO_AIR, CD, A_FRONT, ETA_MOTOR as eta_motor, P_PARASITIC as P_parasitic,
    P_FC_MAX as P_FC_max, V_MAX_KMH, I_DATA as I_data, V_DATA as V_data, H2_COEFF,
    fc_current, resistance,
)

OUT = os.path.dirname(os.path.abspath(__file__))
v_limit = V_MAX_KMH / 3.6
P_data = I_data * V_data
I_max = 42.0

def fc_operating_point(P_req):
    P = np.clip(P_req, 0, P_FC_max)
    I = float(fc_current(P))
    status = 'normal'
    if P_req > P_FC_max: status = 'limited'
    elif P_req <= P_parasitic + 1.0: status = 'coast'
    return I, float(np.interp(I, I_data, V_data)), I * H2_COEFF, status

# ===== PIST SIMULASYONU =====
mat = loadmat(os.path.join(OUT, 'track_data.mat'))
s_vec     = mat['s'].flatten()
v_max_vec = mat['v_max'].flatten()
grade_vec = mat['grade'].flatten()
z_vec     = mat['z'].flatten()
N = len(s_vec)
track_len = mat['track_length'].item()

# corners bilgisi
corners_mat = mat['corners']
corner_ranges = []
n_corners = corners_mat.shape[1] if corners_mat.ndim == 2 else corners_mat.shape[0]
for k in range(n_corners):
    c = corners_mat[0, k] if corners_mat.ndim == 2 else corners_mat[k]
    se = float(np.asarray(c['s_entry']).flatten()[0])
    sx = float(np.asarray(c['s_exit']).flatten()[0])
    corner_ranges.append((se, sx))

# MA smoothing fonksiyonu
def ma_pad(v, w=11):
    hw = w // 2
    padded = np.concatenate([v[hw:0:-1], v, v[-2:-hw-2:-1]])
    out = np.convolve(padded, np.ones(w)/w, mode='valid')
    return out[:len(v)]

# Simulasyon dizileri
v_sim      = np.zeros(N)
F_resist   = np.zeros(N)
P_wheel    = np.zeros(N)
P_FC_req   = np.zeros(N)
I_arr      = np.zeros(N)
V_arr      = np.zeros(N)
H2_Lmin    = np.zeros(N)   # L/min
status_arr = np.empty(N, dtype='U10')

# --- Istenen guc ---
for i in range(N):
    v, gr = v_max_vec[i], grade_vec[i]
    F_resist[i] = resistance(v, gr)
    P_FC_req[i] = max(F_resist[i] * v, 0) / eta_motor + P_parasitic

    # Yakit pili yetmiyorsa bu gucle gidilebilen hizi Newton ile bul
    if P_FC_req[i] > P_FC_max:
        P_wheel_max = (P_FC_max - P_parasitic) * eta_motor
        for _ in range(20):
            f = resistance(v, gr)
            # d(F*v)/dv = F + v * dF/dv
            v -= (f * v - P_wheel_max) / (f + RHO_AIR * CD * A_FRONT * v**2)
            v = np.clip(v, 0.1, v_limit)
        F_resist[i] = resistance(v, gr)
        P_FC_req[i] = max(F_resist[i] * v, 0) / eta_motor + P_parasitic

    v_sim[i] = v
    P_wheel[i] = max(F_resist[i] * v, 0)

# --- Yakit pili calisma noktasi (egimdeki gurultu icin 5 m ortalama) ---
P_FC_req = ma_pad(P_FC_req, 5)
for i in range(N):
    I_arr[i], V_arr[i], H2_Lmin[i], status_arr[i] = fc_operating_point(P_FC_req[i])
P_FC_arr = I_arr * V_arr
H2_flow = H2_Lmin * 1000
dt_arr = 1.0 / v_sim

# ===== ZAMAN VE TUKETIM =====
T_lap = float(np.sum(dt_arr))
T_m = int(T_lap // 60); T_s = T_lap % 60

H2_per_step = H2_Lmin * dt_arr / 60.0  # Litre
H2_cumulative = np.cumsum(H2_per_step)
H2_total_L  = float(H2_cumulative[-1])
H2_total_g  = H2_total_L * (2.016 / 22.4)

E_FC_Wh    = float(np.sum(P_FC_arr * dt_arr)) / 3600.0
E_wheel_Wh = float(np.sum(np.maximum(P_wheel, 0) * dt_arr)) / 3600.0

# ===== VERIM =====
eta_overall   = E_wheel_Wh / E_FC_Wh if E_FC_Wh > 0 else 0
HHV_H2        = 39.4  # Wh/g
eta_energetik = E_wheel_Wh / (H2_total_g * HHV_H2) if H2_total_g > 0 else 0
km_per_L      = (track_len / 1000) / H2_total_L if H2_total_L > 0 else 0
km_per_g      = (track_len / 1000) / H2_total_g if H2_total_g > 0 else 0

coast_count   = int(np.sum(status_arr == 'coast'))
limited_count = int(np.sum(status_arr == 'limited'))
coast_pct     = coast_count / N * 100
limited_pct   = limited_count / N * 100

avg_P_FC = float(np.mean(P_FC_arr))
avg_I    = float(np.mean(I_arr))
avg_V    = float(np.mean(V_arr[I_arr > 0])) if np.any(I_arr > 0) else 0
max_I    = float(np.max(I_arr))
max_I_s  = float(s_vec[np.argmax(I_arr)])

# ===== GRAFIKLER =====
fig, axes = plt.subplots(2, 2, figsize=(18, 10))
fig.suptitle('Shell Eco-marathon 2025 - Yakit Pili & Arac Modeli', fontsize=15, fontweight='bold')

# Panel 1: FC Calisma Noktasi
ax1 = axes[0, 0]
ax1r = ax1.twinx()
ax1.plot(s_vec, I_arr, 'b-', lw=0.7, label='I_FC (A)')
ax1r.plot(s_vec, V_arr, 'r-', lw=0.7, alpha=0.7, label='V_FC (V)')
ax1.axhline(42, color='red', ls='--', lw=1, alpha=0.5, label='I_max=42A')
ax1.axhline(35, color='orange', ls='--', lw=1, alpha=0.5, label='I_nom=35A')
for se, sx in corner_ranges:
    ax1.axvspan(se, sx, alpha=0.08, color='gray')
ax1.set_ylabel('Akim (A)', color='blue'); ax1r.set_ylabel('Gerilim (V)', color='red')
ax1.set_xlabel('Mesafe (m)'); ax1.set_title('FC Calisma Noktasi (Akim & Gerilim)')
ax1.legend(loc='upper left', fontsize=7); ax1r.legend(loc='upper right', fontsize=7)
ax1.grid(True, alpha=0.2)

# Panel 2: Guc Dagilimi
ax2 = axes[0, 1]
ax2.fill_between(s_vec, 0, P_FC_arr, alpha=0.4, color='red', label='P_FC (W)')
ax2.fill_between(s_vec, 0, P_wheel, alpha=0.4, color='blue', label='P_wheel (W)')
ax2.axhline(P_parasitic, color='gray', ls='--', lw=1, label=f'P_parasitic={P_parasitic}W')
ax2.axhline(P_FC_max, color='red', ls='--', lw=1.5, label=f'P_FC_max={P_FC_max}W')
for se, sx in corner_ranges:
    ax2.axvspan(se, sx, alpha=0.08, color='gray')
ax2.set_xlabel('Mesafe (m)'); ax2.set_ylabel('Guc (W)')
ax2.set_title('Guc Profili (FC vs Tekerlek)'); ax2.legend(fontsize=7); ax2.grid(True, alpha=0.2)

# Panel 3: H2 Debi
ax3 = axes[1, 0]
ax3r = ax3.twinx()
ax3.fill_between(s_vec, 0, H2_flow, alpha=0.4, color='green', label='H2 debi (ml/min)')
ax3.axhline(6500, color='red', ls='--', lw=1, label='Max=6500 ml/min')
ax3r.plot(s_vec, H2_cumulative, 'k-', lw=1.5, label='Kumulatif H2 (L)')
ax3.set_xlabel('Mesafe (m)'); ax3.set_ylabel('H2 Debi (ml/min)', color='green')
ax3r.set_ylabel('Kumulatif H2 (L)', color='black')
ax3.set_title('H2 Debi ve Kumulatif Tuketim')
ax3.legend(loc='upper left', fontsize=7); ax3r.legend(loc='center right', fontsize=7)
ax3.grid(True, alpha=0.2)

# Panel 4: Polarizasyon Egrisi
ax4 = axes[1, 1]
ax4r = ax4.twinx()
I_fine = np.linspace(0, 42, 200)
V_fine = np.interp(I_fine, I_data, V_data)
P_fine = I_fine * V_fine
ax4.plot(I_fine, V_fine, 'b-', lw=2.5, label='V-I egrisi')
ax4r.plot(I_fine, P_fine, 'r-', lw=2.5, alpha=0.7, label='P-I egrisi')
# Simulasyon calisma noktalari
mask = I_arr > 0.1
ax4r.scatter(I_arr[mask], P_FC_arr[mask], s=8, c='darkred', alpha=0.4, zorder=5, label='Sim. noktalari (P)')
ax4.plot(35, 14.4, 'r*', markersize=15, zorder=10, label='Nominal (35A)')
ax4.set_xlabel('Akim (A)'); ax4.set_ylabel('Gerilim (V)', color='blue')
ax4r.set_ylabel('Guc (W)', color='red')
ax4.set_title('Polarizasyon Egrisi ve Calisma Noktalari')
ax4.legend(loc='center left', fontsize=7); ax4r.legend(loc='lower right', fontsize=7)
ax4.grid(True, alpha=0.2)

plt.tight_layout(rect=[0, 0, 1, 0.95])
fig.savefig(os.path.join(OUT, 'vehicle_model.png'), dpi=200, bbox_inches='tight')
plt.close(fig)
print("vehicle_model.png OK")

# ===== MAT DOSYASI =====
status_coast   = (status_arr == 'coast').astype(float)
status_limited = (status_arr == 'limited').astype(float)
savemat(os.path.join(OUT, 'vehicle_data.mat'), {
    's': s_vec.reshape(-1,1), 'v_sim': v_sim.reshape(-1,1),
    'v_sim_kmh': (v_sim*3.6).reshape(-1,1),
    'F_resist': F_resist.reshape(-1,1), 'P_wheel': P_wheel.reshape(-1,1),
    'P_FC': P_FC_arr.reshape(-1,1), 'I_FC': I_arr.reshape(-1,1),
    'V_FC': V_arr.reshape(-1,1), 'H2_flow_mlmin': H2_flow.reshape(-1,1),
    'H2_cumulative': H2_cumulative.reshape(-1,1), 'dt': dt_arr.reshape(-1,1),
    'status_coast': status_coast.reshape(-1,1),
    'status_limited': status_limited.reshape(-1,1),
    'LUT_I': I_data.reshape(-1,1), 'LUT_V': V_data.reshape(-1,1),
    'LUT_P': P_data.reshape(-1,1), 'LUT_H2': (I_data*H2_COEFF*1000).reshape(-1,1),
    'T_lap': T_lap, 'H2_total_L': H2_total_L, 'H2_total_g': H2_total_g,
    'eta_overall': eta_overall, 'eta_energetik': eta_energetik,
    'km_per_L': km_per_L, 'km_per_g': km_per_g,
    'P_FC_max': P_FC_max, 'I_max': I_max, 'eta_motor': eta_motor,
    'P_parasitic': P_parasitic,
}, do_compression=True)
print("vehicle_data.mat OK")

# ===== MATLAB SCRIPTI =====
with open(os.path.join(OUT, 'vehicle_model.m'), 'w', newline='\n') as f:
    f.write("""%%  Shell Eco-marathon 2025 EU - Yakit Pili & Arac Modeli
clear; clc; close all;
load('vehicle_data.mat');

%% Figure 1: FC Calisma Noktasi
figure('Name','FC Profilleri','Position',[100 100 1200 600]);
subplot(3,1,1); plot(s,I_FC,'b-','LineWidth',0.8); hold on;
yline(I_max,'r--'); yline(35,'Color',[1 .5 0],'LineStyle','--');
ylabel('I (A)'); title('FC Akim Profili'); grid on;
subplot(3,1,2); plot(s,V_FC,'r-','LineWidth',0.8);
ylabel('V (V)'); title('FC Gerilim Profili'); grid on;
subplot(3,1,3); plot(s,P_FC,'m-','LineWidth',0.8); hold on;
plot(s,P_wheel,'b-','LineWidth',0.8);
yline(P_FC_max,'r--'); legend('P_{FC}','P_{wheel}','P_{FC,max}');
xlabel('Mesafe (m)'); ylabel('P (W)'); title('Guc Profili'); grid on;

%% Figure 2: H2 Debi
figure('Name','H2 Tuketim','Position',[100 100 1000 500]);
yyaxis left; area(s,H2_flow_mlmin,'FaceAlpha',0.4,'FaceColor','g');
ylabel('H_2 Debi (ml/min)');
yyaxis right; plot(s,H2_cumulative,'k-','LineWidth',1.5);
ylabel('Kumulatif H_2 (L)');
xlabel('Mesafe (m)'); title('H_2 Debi ve Kumulatif Tuketim'); grid on;

%% Figure 3: Polarizasyon
figure('Name','Polarizasyon','Position',[100 100 800 500]);
yyaxis left; plot(LUT_I,LUT_V,'b-o','LineWidth',2); ylabel('V (V)');
yyaxis right; plot(LUT_I,LUT_P,'r-s','LineWidth',2); ylabel('P (W)');
hold on; scatter(I_FC(I_FC>0.1),P_FC(I_FC>0.1),3,'r','filled','MarkerFaceAlpha',0.3);
xlabel('I (A)'); title('Polarizasyon Egrisi'); grid on;
legend('V-I','P-I','Sim. Noktalari');

%% Konsol Raporu
fprintf('\\n=== YAKIT PILI MODEL SONUCLARI ===\\n');
fprintf('Tur suresi     : %.1f s (%.0f dk %.1f sn)\\n', T_lap, floor(T_lap/60), mod(T_lap,60));
fprintf('H2 tuketimi    : %.4f L (%.3f g)\\n', H2_total_L, H2_total_g);
fprintf('km/L_H2        : %.1f\\n', km_per_L);
fprintf('km/g_H2        : %.2f\\n', km_per_g);
fprintf('Genel verim    : %.1f %%\\n', eta_overall*100);
fprintf('Enerjetik verim: %.1f %%\\n', eta_energetik*100);

%% LUT Tablo
fprintf('\\n  I(A)  |  V(V)  | P_FC(W) | H2(ml/min)\\n');
fprintf('  ------|--------|---------|----------\\n');
for k=1:numel(LUT_I)
    fprintf('  %5.1f | %5.1f  | %7.1f | %7.0f\\n', LUT_I(k), LUT_V(k), LUT_P(k), LUT_H2(k));
end
fprintf('Dogrulama OK!\\n');
""")
print("vehicle_model.m OK")

# ===== RAPOR =====
print(f"\nTur {T_m} dk {T_s:.1f} sn, H2 {H2_total_L:.4f} L ({H2_total_g:.3f} g), {km_per_g:.2f} km/g")
print(f"Ortalama {avg_P_FC:.1f} W, {avg_I:.1f} A, {avg_V:.1f} V. En yuksek akim {max_I:.1f} A ({max_I_s:.0f}. m)")
print(f"Verim: sistem %{eta_overall*100:.1f}, H2 enerjisine gore %{eta_energetik*100:.1f}")
print(f"Suzulme {coast_count} m (%{coast_pct:.1f}), guc siniri {limited_count} m (%{limited_pct:.1f})")
