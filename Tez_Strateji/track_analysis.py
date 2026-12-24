"""
Pist CSV dosyasindan viraj, egim ve hiz siniri cikarir.
    python track_analysis.py
Cikti: track_data.mat, corner_report.csv, track_analysis.m ve grafikler
"""
import os
import numpy as np
import pandas as pd
from scipy.interpolate import CubicSpline
from scipy.io import savemat
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from dp_config import M_VEH, CRR, CD, A_FRONT, RHO_AIR, G, V_MAX_KMH

OUT = os.path.dirname(os.path.abspath(__file__))
CSV = os.path.join(OUT, 'sem_2025_eu.csv')

# ===== ARAC =====
mu_eff    = 0.35      # bisiklet lastigi surtunme (saha dogrulamasi ile)
t_front   = 0.80      # on aks genisligi (m)
h_cg      = 0.20      # agirlik merkezi yuksekligi (m)
v_limit   = V_MAX_KMH / 3.6
MIN_CORNER_ANGLE = 15 # derece, daha az donen yerler viraj sayilmiyor

# ===== ADIM 1 =====
df = pd.read_csv(CSV); cols = df.columns.tolist()
x_raw, y_raw, z_raw = df[cols[2]].values, df[cols[3]].values, df[cols[1]].values
n_pts = len(x_raw)
closure = np.sqrt((x_raw[-1]-x_raw[0])**2 + (y_raw[-1]-y_raw[0])**2)
print(f"Nokta: {n_pts} | Kapanma: {closure:.2f}m {'OK' if closure<5 else 'ACIK'}")

ds_raw = np.sqrt(np.diff(x_raw)**2 + np.diff(y_raw)**2)
s_raw = np.concatenate([[0], np.cumsum(ds_raw)])
s_max = s_raw[-1]
cs_x = CubicSpline(s_raw, x_raw); cs_y = CubicSpline(s_raw, y_raw); cs_z = CubicSpline(s_raw, z_raw)
s = np.arange(0, int(np.floor(s_max))+1, 1.0)
N = len(s)
# MATLAB ve telemetri tarafi GPS ile calistigi icin enlem / boylam da kaydediliyor
lon_r, lat_r = (np.interp(s, s_raw, df[cols[k]].values) for k in (4, 5))
x_r, y_r, z_r = cs_x(s), cs_y(s), cs_z(s)

def ma_pad(v, w=11):
    hw = w // 2
    padded = np.concatenate([v[hw:0:-1], v, v[-2:-hw-2:-1]])
    out = np.convolve(padded, np.ones(w)/w, mode='valid')
    return out[:len(v)]

# Once 5 m ile GPS gurultusu, sonra 11 m ile genel yumusatma
x_f, y_f, z_f = ma_pad(x_r, 5), ma_pad(y_r, 5), ma_pad(z_r, 5)
x_s, y_s, z_s = ma_pad(x_f, 11), ma_pad(y_f, 11), ma_pad(z_f, 11)

fig_sc, ax_sc = plt.subplots(1,1,figsize=(10,10))
ax_sc.plot(x_r, y_r, 'b-', alpha=0.85, lw=2.5, label='Ham (Orijinal)')
ax_sc.plot(x_s, y_s, 'r-', lw=1.5, label='Smoothed')
ax_sc.set_aspect('equal'); ax_sc.legend(); ax_sc.set_title('Smoothing Oncesi/Sonrasi')
ax_sc.grid(True, alpha=0.3)
fig_sc.savefig(os.path.join(OUT,'smoothing_check.png'), dpi=200, bbox_inches='tight')
plt.close(fig_sc)
print("smoothing_check.png OK")

# ===== ADIM 2: YARICAP (uc noktadan gecen cember) =====
curvature = np.zeros(N)  # 1/R, sola donus +
for i in range(1, N-1):
    p0, p1, p2 = (np.array([x_s[k], y_s[k]]) for k in (i-1, i, i+1))
    a, b, c_ = np.linalg.norm(p1-p0), np.linalg.norm(p2-p1), np.linalg.norm(p2-p0)
    cross = (p1[0]-p0[0])*(p2[1]-p0[1]) - (p1[1]-p0[1])*(p2[0]-p0[0])
    curvature[i] = 2 * cross / (a*b*c_)
curvature[0], curvature[-1] = curvature[1], curvature[-2]
# Yaricap degil egrilik yumusatiliyor. Duzlukte R cok buyuk oldugu icin R'nin
# ortalamasi alininca viraj giris ve cikislari oldugundan genis gorunuyordu.
curvature = ma_pad(curvature, 15)
R = 1.0 / np.maximum(np.abs(curvature), 1e-6)
direction = np.where(curvature > 0, 1, -1)

# ===== ADIM 3: VIRAJ TESPITI =====
R_threshold = 300.0; in_corner = R < R_threshold
dx_s, dy_s = np.gradient(x_s), np.gradient(y_s)
heading_raw = np.degrees(np.arctan2(dy_s, dx_s))
heading = np.degrees(np.unwrap(np.radians(heading_raw)))

segs, start = [], None
for i in range(N):
    if in_corner[i] and start is None: start = i
    elif not in_corner[i] and start is not None: segs.append((start, i-1)); start = None
if start is not None: segs.append((start, N-1))
merged = []
for seg in segs:
    if merged and seg[0]-merged[-1][1] < 15: merged[-1] = (merged[-1][0], seg[1])
    else: merged.append(seg)
merged = [(a,b) for a,b in merged if b-a >= 10]

corners = []
corner_id = 0
for s_en, s_ex in merged:
    seg_R = R[s_en:s_ex+1]; apex_l = np.argmin(seg_R); apex_i = s_en + apex_l
    avg_d = np.mean(direction[s_en:s_ex+1])
    dh = abs(heading[s_ex] - heading[s_en])  # heading unwrap edildi, 180'i gecebilir
    if dh < MIN_CORNER_ANGLE: continue
    corner_id += 1
    corners.append({'id':corner_id, 's_entry':float(s[s_en]), 's_exit':float(s[s_ex]),
        's_apex':float(s[apex_i]), 'R_min':float(seg_R[apex_l]), 'R_avg':float(np.mean(seg_R)),
        'direction':"Sol" if avg_d>0 else "Sag", 'dir_char':"L" if avg_d>0 else "R",
        'angle_deg':float(dh), 'x_entry':float(x_s[s_en]), 'y_entry':float(y_s[s_en]),
        'x_apex':float(x_s[apex_i]), 'y_apex':float(y_s[apex_i]),
        'dz':float(z_s[s_ex]-z_s[s_en]),
        'apex_idx':int(apex_i), 'entry_idx':int(s_en), 'exit_idx':int(s_ex)})
print(f"Viraj: {len(corners)} | Heading toplam: {heading[-1]-heading[0]:.1f} derece")

# ===== ADIM 4: EGIM =====
grade = ma_pad(np.gradient(z_s) * 100, 21)
max_climb = float(np.max(grade)); max_desc = float(np.min(grade))
rms_grade = float(np.sqrt(np.mean(grade**2)))
flat_d = int(np.sum(np.abs(grade) <= 0.5))
climb_z = int(np.sum(grade > 0.5)); desc_z = int(np.sum(grade < -0.5))
print(f"Egim -> Tirmanis: +{max_climb:.2f}% | Inis: {max_desc:.2f}% | RMS: {rms_grade:.2f}%")

# ===== ADIM 5: HIZ SINIRI (kayma ve devrilme) =====
v_kayma = np.sqrt(mu_eff * G * R)
v_devrilme = np.sqrt(G * R * t_front / (2 * h_cg))
v_mx = np.minimum(np.minimum(v_kayma, v_devrilme), v_limit)
v_mx_kmh = v_mx * 3.6

# Apex hizlari
for c in corners:
    c['v_apex'] = float(v_mx_kmh[c['apex_idx']])
    c['v_kayma'] = float(v_kayma[c['apex_idx']] * 3.6)
    c['v_devrilme'] = float(v_devrilme[c['apex_idx']] * 3.6)

avg_v = float(np.mean(v_mx_kmh)); min_v_idx = int(np.argmin(v_mx_kmh))
min_v = float(v_mx_kmh[min_v_idx])
min_v_corner = 0
for c in corners:
    if c['entry_idx'] <= min_v_idx <= c['exit_idx']: min_v_corner = c['id']

sol_v = [c['v_apex'] for c in corners if c['dir_char']=='L']
sag_v = [c['v_apex'] for c in corners if c['dir_char']=='R']
min_v_sol = min(sol_v) if sol_v else V_MAX_KMH
min_v_sag = min(sag_v) if sag_v else V_MAX_KMH
avg_v_sol = np.mean(sol_v) if sol_v else V_MAX_KMH
avg_v_sag = np.mean(sag_v) if sag_v else V_MAX_KMH

full_spd = int(np.sum(v_mx >= v_limit - 0.01)); full_pct = full_spd / N * 100
dt = 1.0 / v_mx; T_lap = float(np.sum(dt)); T_m = int(T_lap // 60); T_s = T_lap % 60

# Tekerlekteki enerji (yuvarlanma + hava + egim)
grade_rad = np.arctan(grade / 100.0)
F_roll = CRR * M_VEH * G * np.cos(grade_rad)
F_aero = 0.5 * RHO_AIR * CD * A_FRONT * v_mx**2
F_grade = M_VEH * G * np.sin(grade_rad)
F_total = F_roll + F_aero + F_grade
dW = np.maximum(F_total, 0) * 1.0  # ds = 1m
E_tot = float(np.sum(dW)); E_wh = E_tot / 3600
print(f"Hiz -> Ort:{avg_v:.1f} Min:{min_v:.1f} km/h | Tur:{T_m}dk{T_s:.1f}sn | E:{E_wh:.2f}Wh")

pd.DataFrame(corners).to_csv(os.path.join(OUT, 'corner_report.csv'), index=False)

# ===== ADIM 6: GORSEL PANO =====
fig, axes = plt.subplots(2, 3, figsize=(20, 12))
fig.suptitle('Shell Eco-marathon 2025 EU - Tadpole Trike Analizi', fontsize=16, fontweight='bold')

ax1 = axes[0,0]
ax1.plot(x_s, y_s, '-', color='gray', lw=1.5, alpha=0.5, zorder=1)
for c in corners:
    ei, xi = c['entry_idx'], c['exit_idx']
    clr = 'blue' if c['dir_char']=='L' else 'red'
    ax1.plot(x_s[ei:xi+1], y_s[ei:xi+1], '-', color=clr, lw=2.5, zorder=2)
    ax1.annotate(str(c['id']), (c['x_apex'], c['y_apex']), fontsize=7, fontweight='bold',
                ha='center', color=clr, bbox=dict(boxstyle='round,pad=0.15', fc='white', alpha=0.8))
ax1.annotate('START', xy=(x_s[0],y_s[0]), xytext=(x_s[0]+20, y_s[0]+20),
            arrowprops=dict(arrowstyle='->', color='green', lw=2), fontsize=8, color='green', fontweight='bold')
ax1.set_aspect('equal'); ax1.set_title('Pist Plani - Viraj Tespiti'); ax1.grid(True, alpha=0.2)

ax2 = axes[0,1]
ax2.fill_between(s, 0, v_mx_kmh, alpha=0.4, color='steelblue')
ax2.plot(s, v_mx_kmh, 'b-', lw=0.8)
ax2.axhline(y=35, color='red', ls='--', lw=1.5, label='v_limit=35 km/h')
for c in corners:
    ax2.axvspan(s[c['entry_idx']], s[c['exit_idx']], alpha=0.1, color='gray')
    ax2.annotate(f"{c['v_apex']:.1f}", (c['s_apex'], c['v_apex']), fontsize=6, ha='center', va='bottom', color='red')
ax2.set_ylim(0, 40); ax2.set_title('Hiz Kisit Profili (v_max)'); ax2.set_xlabel('Mesafe (m)')
ax2.set_ylabel('Hiz (km/h)'); ax2.legend(fontsize=8); ax2.grid(True, alpha=0.2)

ax3 = axes[0,2]
colors_r = np.where(direction > 0, 'blue', np.where(direction < 0, 'red', 'gray'))
for i in range(N):
    ax3.semilogy(s[i], R[i], '.', color=colors_r[i], markersize=0.5)
ax3.axhline(y=300, color='orange', ls='--', lw=1.5, label='R=300m')
ax3.set_title('Viraj Yaricapi (Circumcircle)'); ax3.set_xlabel('Mesafe (m)')
ax3.set_ylabel('R (m)'); ax3.legend(fontsize=8); ax3.grid(True, alpha=0.2)

ax4 = axes[1,0]
ax4.fill_between(s, 0, grade, where=grade>0, alpha=0.4, color='red', label='Tirmanis')
ax4.fill_between(s, 0, grade, where=grade<0, alpha=0.4, color='blue', label='Inis')
ax4.axhline(y=0, color='black', lw=1); ax4.set_title('Boyuna Egim Profili')
ax4.set_xlabel('Mesafe (m)'); ax4.set_ylabel('Egim (%)'); ax4.legend(fontsize=8); ax4.grid(True, alpha=0.2)

ax5 = axes[1,1]
ax5.plot(s, z_s, 'k-', lw=1); ax5.fill_between(s, z_s, min(z_s)-0.5, alpha=0.2, color='brown')
for c in corners: ax5.axvspan(s[c['entry_idx']], s[c['exit_idx']], alpha=0.1, color='gray')
ax5.set_ylim(min(z_s)-0.5, max(z_s)+0.5)
ax5.set_title('Rakim Profili'); ax5.set_xlabel('Mesafe (m)'); ax5.set_ylabel('Rakim (m)'); ax5.grid(True, alpha=0.2)

ax6 = axes[1,2]; ax6.axis('off')
elev_ch = float(np.max(z_s) - np.min(z_s))
minR_c = min(corners, key=lambda c: c['R_min'])
stats_txt = [
    "Arac: Tadpole Trike (2O+1A)",
    f"mu_eff={mu_eff} | t={t_front}m | h_cg={h_cg}m",
    f"Pist: {s_max:.1f}m | Viraj: {len(corners)}",
    f"Min R: {minR_c['R_min']:.1f}m (#{minR_c['id']})",
    f"Rakim farki: {elev_ch:.2f}m",
    f"Max egim: +{max_climb:.2f}% / {max_desc:.2f}%",
    f"Min hiz (Sol): {min_v_sol:.1f} km/h",
    f"Min hiz (Sag): {min_v_sag:.1f} km/h",
    f"Ort hiz: {avg_v:.1f} km/h",
    f"Tur: {T_m}dk {T_s:.1f}sn",
    f"Enerji: {E_wh:.2f} Wh",
]
ax6.text(0.05, 0.97, "OZET ISTATISTIKLER", transform=ax6.transAxes, fontsize=11, fontweight='bold', va='top')
for i, ln in enumerate(stats_txt):
    ax6.text(0.05, 0.88-i*0.075, ln, transform=ax6.transAxes, fontsize=9, va='top')
plt.tight_layout(rect=[0,0,1,0.95])
fig.savefig(os.path.join(OUT,'track_analysis.png'), dpi=200, bbox_inches='tight')
plt.close(fig)
print("track_analysis.png OK")

# ===== ADIM 7: EGIM HARITASI =====
fig7, ax7 = plt.subplots(figsize=(12,12))
pts = np.array([x_s, y_s]).T.reshape(-1,1,2)
sg = np.concatenate([pts[:-1], pts[1:]], axis=1)
lc = LineCollection(sg, cmap='RdBu_r', norm=plt.Normalize(vmin=-1.5, vmax=1.5))
lc.set_array(grade[:-1]); lc.set_linewidth(3); ax7.add_collection(lc)
fig7.colorbar(lc, ax=ax7, shrink=0.7, label='Egim (%)')
ax7.set_xlim(x_s.min()-10, x_s.max()+10); ax7.set_ylim(y_s.min()-10, y_s.max()+10)
ax7.set_aspect('equal'); ax7.set_title('Egim Haritasi', fontsize=14, fontweight='bold')
ax7.grid(True, alpha=0.2)
fig7.savefig(os.path.join(OUT,'grade_map.png'), dpi=200, bbox_inches='tight')
plt.close(fig7)
print("grade_map.png OK")

# ===== ADIM 8A: MAT =====
dir_vec = np.where(R < 300, direction, 0)
c_st = np.zeros((len(corners),), dtype=[('id','O'),('s_entry','O'),('s_apex','O'),('s_exit','O'),
    ('R_min','O'),('R_avg','O'),('direction','O'),('angle_deg','O'),('v_apex','O'),('x_apex','O'),('y_apex','O')])
for i, c in enumerate(corners):
    c_st[i] = (c['id'], c['s_entry'], c['s_apex'], c['s_exit'], c['R_min'], c['R_avg'],
               c['dir_char'], c['angle_deg'], c['v_apex'], c['x_apex'], c['y_apex'])
savemat(os.path.join(OUT,'track_data.mat'), {
    's':s.reshape(-1,1), 'x':x_s.reshape(-1,1), 'y':y_s.reshape(-1,1), 'z':z_s.reshape(-1,1),
    'lat':lat_r.reshape(-1,1), 'lon':lon_r.reshape(-1,1),
    'heading':heading.reshape(-1,1), 'R':R.reshape(-1,1), 'curvature':curvature.reshape(-1,1),
    'grade':grade.reshape(-1,1), 'v_max':v_mx.reshape(-1,1), 'v_max_kmh':v_mx_kmh.reshape(-1,1),
    'direction':dir_vec.reshape(-1,1), 'corners':c_st,
    'track_length':s_max, 'n_corners':len(corners), 'T_lap_estimate':T_lap,
    'v_limit_ms':v_limit, 'v_limit_kmh':35.0, 'mu':mu_eff,
    'elevation_change':elev_ch, 't_front':t_front, 'h_cg':h_cg,
}, do_compression=True)
print("track_data.mat OK")

# ===== ADIM 8B: MATLAB SCRIPT =====
with open(os.path.join(OUT,'track_analysis.m'), 'w', newline='\n') as f:
    f.write("""%%  Shell Eco-marathon 2025 EU - Tadpole Trike Track Analysis
clear; clc; close all; load('track_data.mat');
figure; plot(x,y,'-','Color',[.7 .7 .7],'LineWidth',1.5); hold on;
for k=1:numel(corners), c=corners(k);
  idx=find(s>=c.s_entry & s<=c.s_exit);
  if strcmp(c.direction,'L'), plot(x(idx),y(idx),'b-','LineWidth',2.5);
  else, plot(x(idx),y(idx),'r-','LineWidth',2.5); end
  ai=find(s>=c.s_apex,1); text(x(ai),y(ai),num2str(c.id),'FontSize',8,'FontWeight','bold');
end
plot(x(1),y(1),'g^','MarkerSize',12,'MarkerFaceColor','g');
axis equal; grid on; title('Pist Plani');
figure; area(s,v_max_kmh,'FaceAlpha',0.4); hold on;
yline(v_limit_kmh,'r--'); ylim([0 40]); grid on; title('Hiz Profili');
xlabel('Mesafe (m)'); ylabel('Hiz (km/h)');
figure; semilogy(s,R,'b.','MarkerSize',2); hold on; yline(300,'r--'); grid on; title('Yaricap');
figure;
subplot(2,2,1); plot(s,z,'k-'); grid on; title('Rakim');
subplot(2,2,2); area(s,grade,'FaceAlpha',0.4); grid on; title('Egim');
subplot(2,2,3); plot(s,v_max_kmh,'b-'); hold on; yline(v_limit_kmh,'r--'); ylim([0 40]); grid on; title('Hiz');
subplot(2,2,4); semilogy(s,R,'b.','MarkerSize',2); hold on; yline(300,'r--'); grid on; title('R');
fprintf('\\n=== VIRAJ TABLOSU ===\\n');
for k=1:numel(corners), c=corners(k);
  fprintf('Viraj %2d | Giris:%6.1fm | Apex:%6.1fm | R_min:%6.1fm | %s | %.1f deg | v:%.1f km/h\\n',...
    c.id,c.s_entry,c.s_apex,c.R_min,c.direction,c.angle_deg,c.v_apex); end
fprintf('Pist: %.1fm | Viraj: %d | Tur: %.1fs\\n',track_length,n_corners,T_lap_estimate);
assert(abs(s(end)-track_length)<1,'Mesafe uyusmuyor');
fprintf('Dogrulama OK!\\n');
""")
print("track_analysis.m OK")

# ===== RAPOR =====
print(f"\nPist {s_max:.1f} m, {len(corners)} viraj, rakim farki {elev_ch:.2f} m")
print(f"En dar viraj {minR_c['R_min']:.1f} m (#{minR_c['id']}), en dusuk hiz siniri {min_v:.1f} km/h (#{min_v_corner})")
print(f"Tam hiz {full_spd} m (%{full_pct:.1f}), sinir hizinda tur {T_m} dk {T_s:.1f} sn, {E_wh:.2f} Wh")
print(f"{'#':>3} {'Giris':>7} {'Apex':>7} {'Cikis':>7} {'R_min':>7} {'Yon':>4} {'Aci':>6} {'v_apex':>7}")
for c in corners:
    print(f"{c['id']:3d} {c['s_entry']:7.0f} {c['s_apex']:7.0f} {c['s_exit']:7.0f} "
          f"{c['R_min']:7.1f} {c['direction']:>4} {c['angle_deg']:6.1f} {c['v_apex']:7.1f}")
