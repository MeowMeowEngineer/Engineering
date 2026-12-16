"""노드별 RDM에서 신호가 강한 거리에 가중치를 두는 위치 추정(역투영) 변형 비교.

사용법: python compare_weighting.py [--data data] [--test test]

칸마다 경로별 기대 거리의 호흡 에너지를 빔 이득으로 가중해 더한 점수로 칸을 고른다(사람 수를 안다고 가정).
변형은 경로별 에너지를 어떤 값으로 바꿔 더하는지만 다르다.
"""
import argparse

import numpy as np

from baseline import projection_matrix
from radar_sim import RadarConfig, SceneConfig
from train import load, metrics, oracle_topk


def variants(X):
    e = X.sum(-1)                                            # 호흡 대역 에너지 [B, 경로, 거리]
    snr = e / np.median(e, axis=-1, keepdims=True)           # 경로별 잡음 바닥 대비
    db = 10 * np.log10(snr)
    peak = np.zeros_like(db)
    idx = db.argmax(-1)[..., None]
    np.put_along_axis(peak, idx, np.take_along_axis(db, idx, -1).clip(0, None), -1)
    return {
        "선형 SNR (기본 역투영)": np.clip(snr - 1, 0, None),
        "dB 가중": np.clip(db, 0, None),
        "CFAR 봉우리만 (8 dB 초과, 선형)": np.where(db > 8, snr, 0),
        "CFAR 봉우리만 (8 dB 초과, dB)": np.where(db > 8, db, 0),
        "경로별 최대 봉우리 1개 (dB)": peak,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--test", default="test")
    a = ap.parse_args()
    d = load(a.test, a.data)
    centers = SceneConfig().cell_centers()
    W = projection_matrix(RadarConfig(), SceneConfig())
    print("| 가중 방식 | 완전 일치 | 1명 | 바깥 앞칸 0,3,4,7 (1명) | 안쪽 칸 5,6,9,10 (1명) |")
    print("|---|---|---|---|---|")
    for name, E in variants(d["X"]).items():
        s = np.einsum("bpr,cpr->bc", E, W)
        m = metrics(oracle_topk(s, d["Y"]), d["Y"], d["snr"], centers, d["pos"])
        sc = m["single_by_cell"]
        print(f"| {name} | {100 * m['exact']:.1f}% | {100 * m['by_k'][1]:.1f}% | "
              f"{100 * np.mean([sc[c] for c in (0, 3, 4, 7)]):.0f}% | {100 * np.mean([sc[c] for c in (5, 6, 9, 10)]):.0f}% |")


if __name__ == "__main__":
    main()
