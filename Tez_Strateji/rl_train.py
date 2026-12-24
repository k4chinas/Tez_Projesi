"""
PPO egitimi. Once DP surusunu taklit ederek baslar, sonra ortamda kendi egitilir.
    python rl_train.py                      # egit ve dene
    python rl_train.py --skip-train         # kayitli modeli dene
    python rl_train.py --timesteps 1000000
Cikti: ppo_optimal_policy.zip, rl_result.mat, rl_vs_dp_comparison.png
"""
import os
import argparse
import numpy as np
import torch
import torch.nn as nn
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from scipy.io import loadmat, savemat
from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import BaseCallback
from stable_baselines3.common.vec_env import DummyVecEnv
from dp_config import T_MAX, P_FC_MAX, print_result
from track_loader import load_track
from rl_env import FCEVEnv, power_to_action

OUT = os.path.dirname(os.path.abspath(__file__))
MODEL = os.path.join(OUT, 'ppo_optimal_policy.zip')
N_ENVS = 4


class LapPrinter(BaseCallback):
    """Biten turlarin ortalamasini yazar"""

    def __init__(self, every=20):
        super().__init__()
        self.every = every
        self.laps = []

    def _on_step(self):
        for info, done in zip(self.locals['infos'], self.locals['dones']):
            if done:
                self.laps.append((info['t_total'], info['h2_total']))
                if len(self.laps) % self.every == 0:
                    t, h2 = np.array(self.laps[-self.every:]).T
                    print(f"  {self.num_timesteps:>8d} adim | T = {t.mean():.1f} s | H2 = {h2.mean():.4f} L | "
                          f"zamaninda %{np.mean(t <= T_MAX) * 100:.0f}")
        return True


def load_dp():
    path = os.path.join(OUT, 'dp_solution.mat')
    if not os.path.exists(path):
        print("dp_solution.mat yok, once optimal_strategy.py calistirin. DP'siz devam ediliyor.")
        return None
    mat = loadmat(path)
    return {
        's': mat['s'].flatten(), 'v_kmh': mat['v_dp_kmh'].flatten(), 'P_fc': mat['P_fc_dp'].flatten(),
        'h2_cumulative': mat['h2_cum_dp'].flatten(),
        'T_total': mat['T_dp'].item(), 'H2_total_L': mat['H2_dp'].item(),
    }


def imitate_dp(model, track, dp, epochs=300):
    """PPO'ya baslamadan once agi DP'nin guc profiline yaklastirir"""
    env = FCEVEnv(track, domain_rand=False)
    obs, _ = env.reset()
    obs_list, act_list = [], []
    for p_fc in dp['P_fc']:
        action = [float(power_to_action(p_fc))]
        obs_list.append(obs)
        act_list.append(action)
        obs, _, done, _, _ = env.step(action)
        if done:
            break
    x = torch.as_tensor(np.array(obs_list), dtype=torch.float32, device=model.device)
    y = torch.as_tensor(np.array(act_list), dtype=torch.float32, device=model.device)

    # PPO'nun optimizer'ina dokunmamak icin ayri bir Adam
    opt = torch.optim.Adam(model.policy.parameters(), lr=1e-3)
    for epoch in range(1, epochs + 1):
        for idx in torch.randperm(len(x), device=x.device).split(132):
            latent, _ = model.policy.mlp_extractor(model.policy.extract_features(x[idx]))
            loss = nn.functional.mse_loss(model.policy.action_net(latent), y[idx])
            opt.zero_grad()
            loss.backward()
            opt.step()
        if epoch % 100 == 0:
            print(f"  taklit {epoch}/{epochs}, hata {loss.item():.5f}")


def train(track, dp, timesteps, seed):
    envs = DummyVecEnv([lambda: FCEVEnv(track) for _ in range(N_ENVS)])
    model = PPO(
        'MlpPolicy', envs,
        learning_rate=3e-4,
        n_steps=track.N,        # her guncellemede ortam basina tam bir tur
        batch_size=132,
        n_epochs=10,
        gamma=0.9999,           # turun sonundaki sure cezasi basa kadar ulassin
        gae_lambda=0.95,
        ent_coef=0.001,
        policy_kwargs=dict(net_arch=dict(pi=[256, 256], vf=[256, 256])),
        seed=seed,
    )
    if dp is not None:
        imitate_dp(model, track, dp)
    model.learn(total_timesteps=timesteps, callback=LapPrinter())
    model.save(MODEL)
    return model


def plot_comparison(track, dp, rl):
    fig, ax = plt.subplots(3, 1, figsize=(15, 12), sharex=True)
    fig.suptitle('DP ve PPO karsilastirmasi', fontsize=15)
    ax[0].fill_between(track.s, 0, track.v_max_ms * 3.6, alpha=0.12, color='gray', label='v_max')
    for res, c, name in ((dp, 'b', 'DP'), (rl, 'r', 'PPO')):
        if res is None:
            continue
        ax[0].plot(res['s'], res['v_kmh'], c, lw=1.2, label=f"{name} ({res['T_total']:.1f} s)")
        ax[1].plot(res['s'], res['P_fc'], c, lw=1.0, alpha=0.7, label=name)
        ax[2].plot(res['s'], res['h2_cumulative'], c, label=f"{name} ({res['H2_total_L']:.4f} L)")
    ax[0].set(ylabel='Hiz (km/h)', ylim=(0, 40))
    ax[1].set(ylabel='Yakit pili gucu (W)', ylim=(0, P_FC_MAX))
    ax[2].set(ylabel='Toplam H2 (L)', xlabel='Mesafe (m)')
    for a in ax:
        a.legend(fontsize=9)
        a.grid(True, alpha=0.3)
    fig.tight_layout(rect=[0, 0, 1, 0.97])
    fig.savefig(os.path.join(OUT, 'rl_vs_dp_comparison.png'), dpi=200)
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--skip-train', action='store_true', help='kayitli modeli kullan')
    parser.add_argument('--timesteps', type=int, default=5_000_000)
    parser.add_argument('--seed', type=int, default=42)
    args = parser.parse_args()

    track = load_track()
    dp = load_dp()
    model = PPO.load(MODEL) if args.skip_train else train(track, dp, args.timesteps, args.seed)

    rl = FCEVEnv(track, domain_rand=False).rollout(model)
    print_result('PPO', rl)
    if dp is not None:
        print(f"  DP'ye gore H2 farki %{(rl['H2_total_L'] / dp['H2_total_L'] - 1) * 100:+.1f}")
    savemat(os.path.join(OUT, 'rl_result.mat'), rl, do_compression=True)
    plot_comparison(track, dp, rl)
    print("rl_result.mat ve rl_vs_dp_comparison.png kaydedildi")


if __name__ == '__main__':
    main()
