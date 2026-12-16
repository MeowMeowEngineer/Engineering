"""데이터셋 생성. 사용법: python make_dataset.py [--quick]

출력 data/*.npz:
  X     [B, 9, R, F]  호흡 대역 RDM (선형 전력, float32)
  Y     [B, 16]       칸 점유 (0/1)
  pos   [B, 3, 2]     사람 실제 좌표 (없으면 NaN)
  eps, t              벽 유전율·두께
  snr                 기준 SNR [dB]
"""
import argparse
import os
from functools import partial
from multiprocessing import Pool

import numpy as np

from radar_sim import RadarConfig, SceneConfig, generate_one, shifted_scene

SPLITS = {  # 이름: (시드 시작, 개수, 환경)
    "train": (0, 24000, "base"),
    "val": (1_000_000, 3000, "base"),
    "test": (2_000_000, 4000, "base"),
    "test_shift": (3_000_000, 4000, "shift"),
}


def build(name, seed0, n, env, out_dir, procs=4, beam=15.0, tilt=16.0):
    radar = RadarConfig(beam_hpbw_deg=beam, node_tilt_deg=(-tilt, 0.0, tilt))
    scene = SceneConfig() if env == "base" else shifted_scene()
    fn = partial(generate_one, radar=radar, scene=scene)
    with Pool(procs) as pool:
        res = pool.map(fn, range(seed0, seed0 + n), chunksize=64)
    X, Y, P, E, T, S = map(np.stack, zip(*res))
    np.savez_compressed(os.path.join(out_dir, f"{name}.npz"), X=X, Y=Y, pos=P, eps=E, t=T, snr=S)
    print(f"{name}: X{X.shape} 평균 인원 {Y.sum(1).mean():.2f}", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="각 분할 1/10 크기")
    ap.add_argument("--out", default="data")
    ap.add_argument("--beam", type=float, default=15.0, help="반전력 빔폭 [deg]")
    ap.add_argument("--tilt", type=float, default=16.0, help="바깥 노드 기울기 [deg]")
    ap.add_argument("--frac", type=float, default=1.0, help="분할 크기 비율")
    ap.add_argument("--splits", nargs="+", default=list(SPLITS))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for name in a.splits:
        s0, n, env = SPLITS[name]
        n = int(n * (0.1 if a.quick else a.frac))
        build(name, s0, n, env, a.out, beam=a.beam, tilt=a.tilt)
