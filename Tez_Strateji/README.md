# Yarış Stratejisi

**Türkçe** · [English](#english)

1320 m'lik pistte bir turu en fazla 216 saniyede, en az hidrojenle tamamlayan sürüşü arar.

```
pip install -r requirements.txt
python track_analysis.py            # pist: viraj, eğim, hız sınırı
python vehicle_model.py             # yakıt pili çalışma noktaları
python optimal_strategy.py          # dinamik programlama (DP)
python dp_distill.py                # DP'yi küçük bir sinir ağına öğretir
python rl_train.py --skip-train     # kayıtlı PPO modelini dener (parametresiz: yeniden eğitir)
python generate_strategy_report.py  # sürücü için gaz / süzülme tablosu
python plot_strategy_map.py
```

Araç ve yakıt pili sabitleri `dp_config.py` içinde. Bütün yöntemler aynı `vehicle_step` fonksiyonunu
kullanır, sonuçlar bu yüzden doğrudan karşılaştırılabilir.

## Sonuçlar (bir tur, 10 km/h ile giriş)

| Yöntem | Süre (s) | H2 (L) |
|---|---|---|
| Sabit hız (23 km/h) | 216.0 | 1.793 |
| DP | 215.3 | 1.702 |
| MLP (DP'den öğrenen) | 215.9 | 1.708 |
| PPO | 197.2 | 1.903 |

- PPO modeli parazitik güç ve adım hesabı düzeltilmeden önce eğitildi, burada yeni model ile sadece
  denendi. Turu gereğinden hızlı bitirdiği için fazla harcıyor, yeniden eğitilirse düzelmesi beklenir.
- Sürücü tablosu PPO'dan üretiliyor, çünkü DP ve MLP neredeyse sürekli düşük güçle gidiyor ve
  gaz / süzülme olarak uygulanması zor.
- Motor verimi sabit (%87) alındı. Düşük yükte verim düştüğü için gerçek araçta DP'nin düşük güçlü
  sürüşü bu kadar iyi çıkmayabilir.

## English

Looks for the driving profile that finishes one lap of the 1320 m track in at most 216 seconds with the
least hydrogen.

```
pip install -r requirements.txt
python track_analysis.py            # track: corners, slope, speed limit
python vehicle_model.py             # fuel cell operating points
python optimal_strategy.py          # dynamic programming (DP)
python dp_distill.py                # teaches the DP result to a small neural network
python rl_train.py --skip-train     # runs the saved PPO model (without the option: trains again)
python generate_strategy_report.py  # throttle / coast table for the driver
python plot_strategy_map.py
```

Car and fuel cell constants are in `dp_config.py`. All methods use the same `vehicle_step` function, so
the results can be compared directly.

**Results (one lap, entering at 10 km/h)**

| Method | Time (s) | H2 (L) |
|---|---|---|
| Constant speed (23 km/h) | 216.0 | 1.793 |
| DP | 215.3 | 1.702 |
| MLP (learned from DP) | 215.9 | 1.708 |
| PPO | 197.2 | 1.903 |

- The PPO model was trained before the parasitic power and step calculation were fixed, here it was only
  run with the new model. It finishes the lap faster than needed and uses more. Training it again should help.
- The driver table comes from PPO, because DP and MLP drive at low power almost all the time, which is hard
  to follow as throttle / coast.
- Motor efficiency is a constant 87 %. It drops at low load, so the low power driving of DP may not do this
  well in the real car.
