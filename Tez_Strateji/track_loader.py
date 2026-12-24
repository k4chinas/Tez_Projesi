"""track_data.mat dosyasindan 1 m aralikli pist verisini okur."""
import os
import numpy as np
from scipy.io import loadmat
from dp_config import S_MAX, DS, V_MAX_KMH

OUT = os.path.dirname(os.path.abspath(__file__))


class TrackData:
    def __init__(self, s, grade_pct, v_max_ms, elevation, x=None, y=None):
        self.s = s
        self.grade_pct = grade_pct
        self.v_max_ms = np.clip(v_max_ms, 0, V_MAX_KMH / 3.6)
        self.elevation = elevation
        self.x = x
        self.y = y
        self.N = len(s)


def load_real_track():
    mat = loadmat(os.path.join(OUT, 'track_data.mat'))
    s_raw = mat['s'].flatten()
    s = np.arange(0, S_MAX, DS)
    # Pist 1320 m'den birkac metre farkli cikiyor, oransal olarak yeniden orneklendi
    s_map = s / s[-1] * s_raw[-1]
    grade, v_max, z, x, y = (np.interp(s_map, s_raw, mat[k].flatten())
                             for k in ('grade', 'v_max', 'z', 'x', 'y'))
    return TrackData(s, grade, v_max, z, x, y)


def dummy_track():
    """Gercek veri olmadan denemek icin basit bir pist: tirmanis, inis, iki viraj"""
    s = np.arange(0, S_MAX, DS)
    grade = np.zeros(len(s))
    v_max = np.full(len(s), V_MAX_KMH / 3.6)
    grade[300:500] = 2.0
    grade[650:850] = -1.5
    grade[1100:1200] = 1.0
    v_max[850:950] = 18.0 / 3.6
    v_max[1200:1280] = 25.0 / 3.6
    grade = np.convolve(grade, np.ones(15) / 15, mode='same')
    return TrackData(s, grade, v_max, 205.0 + np.cumsum(grade / 100.0 * DS))


def load_track(use_real=True):
    if use_real and os.path.exists(os.path.join(OUT, 'track_data.mat')):
        track = load_real_track()
    else:
        print("track_data.mat kullanilmiyor, dummy pist ile devam")
        track = dummy_track()
    print(f"Pist: {track.N} m, egim %{track.grade_pct.min():.2f} / %{track.grade_pct.max():.2f}, "
          f"en dusuk hiz siniri {track.v_max_ms.min() * 3.6:.1f} km/h")
    return track
