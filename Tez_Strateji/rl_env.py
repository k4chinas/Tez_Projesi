"""
PPO icin Gymnasium ortami. Fizik dp_config.vehicle_step ile ayni, her adim pistte 1 m.

Gozlem : [konum, hiz / hiz siniri, egim, kalan sure orani, hiz / 40 km/h, 50 m ilerideki egim]
Aksiyon: [-1, 1] -> yakit pili gucu 0..500 W (parazitik yukun altina inmez)
"""
import numpy as np
import gymnasium as gym
from gymnasium import spaces
from dp_config import CRR, CD, V0_KMH, V_MIN_CALC, T_MAX, P_FC_MAX, P_PARASITIC, vehicle_step, make_result
from track_loader import load_track

# Odul katsayilari
W_H2 = 100.0         # litre basina
W_SPEED = 50.0       # hiz siniri asimi, m/s basina
W_CHATTER = 0.0001   # guc degisimi, W basina
W_TIME = 1.25        # saniye basina
W_LATE = 1000.0      # T_MAX asilirsa, tur sonunda
LOOKAHEAD = 50       # m


def action_to_power(action):
    return float(np.clip((action + 1.0) / 2.0 * P_FC_MAX, P_PARASITIC, P_FC_MAX))


def power_to_action(p_fc):
    return np.asarray(p_fc) / P_FC_MAX * 2.0 - 1.0


class FCEVEnv(gym.Env):
    def __init__(self, track=None, domain_rand=True):
        super().__init__()
        self.track = track if track is not None else load_track()
        self.domain_rand = domain_rand
        self.observation_space = spaces.Box(
            low=np.array([0, 0, -5, -1, 0, -5], dtype=np.float32),
            high=np.array([1, 2, 5, 1, 1.5, 5], dtype=np.float32))
        self.action_space = spaces.Box(-1.0, 1.0, shape=(1,), dtype=np.float32)
        self.reset()

    def _obs(self):
        i = min(self.s, self.track.N - 1)
        ahead = min(i + LOOKAHEAD, self.track.N - 1)
        obs = np.array([
            i / (self.track.N - 1),
            self.v / max(self.track.v_max_ms[i], V_MIN_CALC),
            self.track.grade_pct[i],
            (T_MAX - self.t_total) / T_MAX,
            self.v * 3.6 / 40.0,
            self.track.grade_pct[ahead],
        ], dtype=np.float32)
        return np.clip(obs, self.observation_space.low, self.observation_space.high)

    def reset(self, seed=None, options=None):
        super().reset(seed=seed)
        self.crr, self.cd, v0 = CRR, CD, V0_KMH
        if self.domain_rand:
            # Ajan tek bir arac degerini ezberlemesin
            self.crr *= 1.0 + self.np_random.uniform(-0.05, 0.05)
            self.cd *= 1.0 + self.np_random.uniform(-0.03, 0.03)
            v0 += self.np_random.uniform(-2.0, 2.0)
        self.s = 0
        self.v = v0 / 3.6
        self.t_total = 0.0
        self.h2_total = 0.0
        self.p_prev = P_PARASITIC
        return self._obs(), {}

    def step(self, action):
        p_fc = action_to_power(float(np.asarray(action).flat[0]))
        v_next, dt, h2 = vehicle_step(self.v, p_fc, self.track.grade_pct[self.s], self.crr, self.cd)
        self.s += 1
        self.t_total += float(dt)
        self.h2_total += float(h2)

        v_limit = self.track.v_max_ms[min(self.s, self.track.N - 1)]
        reward = -(W_H2 * h2
                   + W_TIME * dt
                   + W_SPEED * max(0.0, v_next - v_limit)
                   + W_CHATTER * abs(p_fc - self.p_prev))
        self.v = float(min(v_next, v_limit))
        self.p_prev = p_fc

        done = self.s >= self.track.N
        if done:
            late = (self.t_total - T_MAX) / T_MAX
            reward += -W_LATE * late if late > 0 else 20.0 + W_LATE * 0.2 * min(-late, 0.1)

        info = {'h2_total': self.h2_total, 't_total': self.t_total,
                'p_fc': p_fc, 'h2': float(h2), 'dt': float(dt)}
        return self._obs(), float(reward), done, False, info

    def rollout(self, model):
        """Egitilmis modelle rastgelelik olmadan bir tur"""
        old, self.domain_rand = self.domain_rand, False
        obs, _ = self.reset()
        rows, done = [], False
        while not done:
            v = self.v
            action, _ = model.predict(obs, deterministic=True)
            obs, _, done, _, info = self.step(action)
            rows.append((v, info['p_fc'], info['h2'], info['dt']))
        self.domain_rand = old
        return make_result(self.track.s, *zip(*rows))
