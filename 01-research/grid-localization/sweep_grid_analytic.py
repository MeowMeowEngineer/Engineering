"""해석 모델로 격자 크기를 바꿔 가며 역투영과 CNN을 비교한다.

사용법: python sweep_grid_analytic.py [--grid 6 5.5 5 4.5 4] [--tilt 0 8 16]

- 칸 수는 4x4로 두고 격자 한 변을 줄인다. 칸 크기 = 한 변 / 4, 격자 중심은 교실 중앙(y = 4.25 m).
- 칸 안 위치 흔들림도 칸 크기에 비례해 줄인다(1.5 m 칸에서 ±0.35 m).
- 레이트레이싱 스윕(raytracing/sweep_beam.py --grid)과 같은 표본 수·학습 설정을 쓴다.
"""
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse
import json
import os
import time
from dataclasses import replace
from functools import partial
from multiprocessing import Pool

import numpy as np

from radar_sim import RadarConfig, SceneConfig, generate_one


def summarize(m):
    sc = m["single_by_cell"]
    return dict(exact=m["exact"], cell_f1=m["cell_f1"], by_k=m["by_k"], by_snr=m["by_snr"],
                single_by_cell=sc, single_mean=float(np.nanmean(sc)))


def gen(radar, scene, s0, n):
    with Pool(4) as pool:
        res = pool.map(partial(generate_one, radar=radar, scene=scene), range(s0, s0 + n), chunksize=64)
    X, Y, P, _, _, S = map(np.stack, zip(*res))
    return dict(X=X, Y=Y, pos=P, snr=S)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--grid", type=float, nargs="+", default=[6, 5.5, 5, 4.5, 4])
    ap.add_argument("--tilt", type=float, nargs="+", default=[0, 8, 16])
    ap.add_argument("--hpbw", type=float, default=15.0)
    ap.add_argument("--n-train", type=int, default=6000)
    ap.add_argument("--n-val", type=int, default=1000)
    ap.add_argument("--n-test", type=int, default=2000)
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--models", nargs="+", default=["dl_9path"], help="dl_9path, dl_mono")
    ap.add_argument("--out", default="sweep_grid_analytic.json")
    a = ap.parse_args()

    import torch
    from baseline import backprojection_scores, projection_matrix
    from train import metrics, oracle_topk, predict, preprocess, train_model
    torch.set_num_threads(4)

    res = json.load(open(a.out)) if os.path.exists(a.out) else {}
    for L in a.grid:
        c = L / 4
        scene = replace(SceneConfig(), cell=c, grid_y0=4.25 - 1.5 * c, jitter=0.35 * c / 1.5)
        for tilt in a.tilt:
            key = f"grid{L:g}_hpbw{a.hpbw:g}_tilt{tilt:g}"
            if key in res:
                continue
            t0 = time.time()
            rk = dict(beam_hpbw_deg=a.hpbw, node_tilt_deg=(-tilt, 0.0, tilt))
            radar, radar_m = RadarConfig(**rk), RadarConfig(use_bistatic=False, **rk)
            mono = [k for k, (i, j) in enumerate(radar.paths) if i == j]
            tr = gen(radar, scene, 0, a.n_train)
            va = gen(radar, scene, 1_000_000, a.n_val)
            te = gen(radar, scene, 2_000_000, a.n_test)
            centers = scene.cell_centers()
            r = dict(grid=L, cell=c, hpbw=a.hpbw, tilt=tilt)
            for name, sel, rc in [("bp_9path", slice(None), radar), ("bp_mono", mono, radar_m)]:
                s = backprojection_scores(te["X"][:, sel], projection_matrix(rc, scene))
                r[name] = summarize(metrics(oracle_topk(s, te["Y"]), te["Y"], te["snr"], centers, te["pos"]))
            for name, sel in [(n, s) for n, s in [("dl_9path", slice(None)), ("dl_mono", mono)] if n in a.models]:
                model = train_model(preprocess(tr["X"][:, sel]), tr["Y"], preprocess(va["X"][:, sel]), va["Y"],
                                    a.epochs, seed=0)
                prob = predict(model, preprocess(te["X"][:, sel]))
                r[name] = summarize(metrics((prob > 0.5).astype(np.float32), te["Y"], te["snr"], centers, te["pos"]))
                r[name + "_oracle"] = summarize(metrics(oracle_topk(prob, te["Y"]), te["Y"], te["snr"], centers,
                                                        te["pos"]))
            r["sec"] = time.time() - t0
            res[key] = r
            json.dump(res, open(a.out, "w"), indent=1, ensure_ascii=False)
            print(f"{key}: CNN9 {r['dl_9path']['exact']:.3f} / 오라클 {r['dl_9path_oracle']['exact']:.3f}, "
                  f"BP9 {r['bp_9path']['exact']:.3f}, "
                  f"BP mono {r['bp_mono']['exact']:.3f}  ({r['sec']:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
