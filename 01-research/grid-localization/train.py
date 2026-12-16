"""격자 위치 추정 CNN 학습·평가와 역투영 비교.

사용법: python train.py [--epochs 40] [--seeds 0 1 2]
결과: results.json, 학습된 모델 models/*.pt

실험
  dl_9path   : 9개 TX-RX 경로(단일상태 3 + 이중상태 6)의 호흡 대역 RDM 입력 CNN
  dl_mono    : 단일상태 3경로만 입력 (이중상태 경로의 기여 확인)
  bp_9path   : 역투영 (사람 수를 아는 경우만 가능, oracle K)
  bp_mono    : 역투영, 단일상태 3경로
"""
import argparse
import json
import os
import time

import numpy as np
import torch
import torch.nn as nn

from baseline import backprojection_scores, predict_topk, projection_matrix
from radar_sim import RadarConfig, SceneConfig

torch.set_num_threads(4)


def load(name, d="data"):
    z = np.load(os.path.join(d, f"{name}.npz"))
    return {k: z[k] for k in z.files}


def preprocess(X):
    """선형 전력 -> 로그, 표본마다 전체 경로 공통으로 표준화 (경로 간 상대 세기는 보존)."""
    L = np.log10(X + 1e-12)
    mu = L.mean(axis=(1, 2, 3), keepdims=True)
    sd = L.std(axis=(1, 2, 3), keepdims=True) + 1e-6
    return ((L - mu) / sd).astype(np.float32)


class GridNet(nn.Module):
    """입력 [B, 경로, 거리빈, 호흡주파수빈] -> 칸별 점유 로짓 [B, 16].

    경로를 입력 채널로 넣어 첫 층부터 9개 경로를 함께 본다(초기 융합).
    거리 축 위치가 곧 위치 정보이므로 거리 축은 전역 풀링하지 않고, 호흡 주파수 축만 최댓값 풀링한다.
    """

    def __init__(self, n_paths, n_range, n_cells=16, width=48):
        super().__init__()
        w = width

        def block(i, o):
            return nn.Sequential(nn.Conv2d(i, o, 3, padding=1), nn.BatchNorm2d(o), nn.ReLU())

        self.enc = nn.Sequential(block(n_paths, w), block(w, w), block(w, 2 * w))
        self.head = nn.Sequential(
            nn.Flatten(), nn.Dropout(0.3),
            nn.Linear(2 * w * n_range, 256), nn.ReLU(), nn.Dropout(0.3),
            nn.Linear(256, n_cells))

    def forward(self, x):
        h = self.enc(x).amax(dim=-1)  # 호흡 주파수 축 최댓값 -> [B, C, R]
        return self.head(h)


def train_model(Xtr, Ytr, Xva, Yva, epochs, seed, bs=256, lr=2e-3):
    torch.manual_seed(seed)
    np.random.seed(seed)
    model = GridNet(Xtr.shape[1], Xtr.shape[2], Ytr.shape[1])
    opt = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=1e-3)
    steps = epochs * int(np.ceil(len(Xtr) / bs))
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=lr, total_steps=steps)
    lossf = nn.BCEWithLogitsLoss()
    Xt, Yt = torch.from_numpy(Xtr), torch.from_numpy(Ytr)
    best, best_state = -1, None
    for ep in range(epochs):
        model.train()
        perm = torch.randperm(len(Xt))
        for b in range(0, len(Xt), bs):
            idx = perm[b:b + bs]
            opt.zero_grad()
            loss = lossf(model(Xt[idx]), Yt[idx])
            loss.backward()
            opt.step()
            sched.step()
        p = predict(model, Xva)
        acc = exact_match((p > 0.5).astype(np.float32), Yva)
        if acc > best:
            best, best_state = acc, {k: v.clone() for k, v in model.state_dict().items()}
        if ep % 5 == 4 or ep == epochs - 1:
            print(f"  ep {ep + 1:3d} loss {loss.item():.4f} val exact {acc:.3f}", flush=True)
    model.load_state_dict(best_state)
    return model


@torch.no_grad()
def predict(model, X, bs=1024):
    model.eval()
    out = [torch.sigmoid(model(torch.from_numpy(X[b:b + bs]))).numpy() for b in range(0, len(X), bs)]
    return np.concatenate(out)


# ------------------------------------------------------------------ 지표 ----

def exact_match(P, Y):
    return float((P == Y).all(1).mean())


def metrics(P, Y, snr, centers, pos):
    """P: 0/1 예측 [B,16]."""
    tp = (P * Y).sum(); fp = (P * (1 - Y)).sum(); fn = ((1 - P) * Y).sum()
    K = Y.sum(1)
    out = dict(
        exact=exact_match(P, Y),
        cell_f1=float(2 * tp / (2 * tp + fp + fn)),
        count_acc=float((P.sum(1) == K).mean()),
        by_k={int(k): exact_match(P[K == k], Y[K == k]) for k in np.unique(K)},
        by_snr={},
    )
    for lo in (10, 20, 30):
        m = (snr >= lo) & (snr < lo + 10)
        out["by_snr"][f"{lo}-{lo + 10}"] = exact_match(P[m], Y[m])
    # 1명일 때 칸별 정답률 (빔 커버리지에 따른 차이 확인용)
    one_k = K == 1
    out["single_by_cell"] = [float((P[one_k & (Y[:, c] == 1)] == Y[one_k & (Y[:, c] == 1)]).all(1).mean())
                             for c in range(Y.shape[1])]
    # 1명일 때: 예측 칸 중심과 실제 위치 사이 거리
    one = (K == 1) & (P.sum(1) == 1)
    if one.any():
        err = np.linalg.norm(centers[P[one].argmax(1)] - pos[one, 0], axis=1)
        out["single_err_m_median"] = float(np.median(err))
    return out


def oracle_topk(scores, Y):
    return predict_topk(scores, Y.sum(1)).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--seeds", type=int, nargs="+", default=[0])
    ap.add_argument("--data", default="data")
    ap.add_argument("--beam", type=float, default=15.0)
    ap.add_argument("--tilt", type=float, default=16.0, help="가장 바깥 노드 기울기 [도], 안쪽 노드는 x에 비례")
    ap.add_argument("--node-x", type=float, nargs="+", default=list(RadarConfig.node_x))
    ap.add_argument("--tests", nargs="+", default=["test", "test_shift"])
    ap.add_argument("--models", nargs="+", default=["dl_9path", "dl_mono"])
    ap.add_argument("--out", default="results.json")
    a = ap.parse_args()

    tr, va = load("train", a.data), load("val", a.data)
    tests = {tn: load(tn, a.data) for tn in a.tests}
    centers = SceneConfig().cell_centers()
    xm = max(abs(x) for x in a.node_x)
    rk = dict(beam_hpbw_deg=a.beam, node_x=tuple(a.node_x),
              node_tilt_deg=tuple(a.tilt * x / xm for x in a.node_x))
    radar9 = RadarConfig(**rk)
    MONO = [k for k, (i, j) in enumerate(radar9.paths) if i == j]   # 단일상태 경로 위치
    radar_m = RadarConfig(use_bistatic=False, **rk)
    W9 = projection_matrix(radar9, SceneConfig())
    Wm = projection_matrix(radar_m, SceneConfig())

    results = {}
    mdir = os.path.join("models", os.path.basename(os.path.normpath(a.data)))
    os.makedirs(mdir, exist_ok=True)

    # 역투영 (학습 없음)
    for name, sel, W in [("bp_9path", slice(None), W9), ("bp_mono", MONO, Wm)]:
        results[name] = {}
        for tn, d in tests.items():
            s = backprojection_scores(d["X"][:, sel], W)
            results[name][tn] = {"oracle_k": metrics(oracle_topk(s, d["Y"]), d["Y"], d["snr"], centers, d["pos"])}
        print(name, {tn: round(v["oracle_k"]["exact"], 3) for tn, v in results[name].items()})

    # CNN
    for name, sel in [(n, s) for n, s in [("dl_9path", slice(None)), ("dl_mono", MONO)] if n in a.models]:
        runs = []
        for seed in a.seeds:
            t0 = time.time()
            print(f"[{name}] seed {seed}", flush=True)
            model = train_model(preprocess(tr["X"][:, sel]), tr["Y"], preprocess(va["X"][:, sel]), va["Y"],
                                a.epochs, seed)
            torch.save(model.state_dict(), f"{mdir}/{name}_s{seed}.pt")
            r = {"train_sec": time.time() - t0}
            for tn, d in tests.items():
                prob = predict(model, preprocess(d["X"][:, sel]))
                np.save(f"{mdir}/{name}_s{seed}_{tn}_prob.npy", prob)
                r[tn] = {"threshold": metrics((prob > 0.5).astype(np.float32), d["Y"], d["snr"], centers, d["pos"]),
                         "oracle_k": metrics(oracle_topk(prob, d["Y"]), d["Y"], d["snr"], centers, d["pos"])}
            runs.append(r)
            print("  " + "  ".join(f"{tn} exact {r[tn]['threshold']['exact']:.3f}" for tn in tests)
                  + f"  ({r['train_sec']:.0f}s)", flush=True)
        results[name] = runs
    with open(a.out, "w") as f:
        json.dump(results, f, indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
