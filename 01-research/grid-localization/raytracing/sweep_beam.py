"""레이트레이싱 경로 목록으로 빔폭 x 바깥 노드 기울기를 바꿔 가며 위치 추정 성능을 비교한다.

사용법: python sweep_beam.py [--table table_base.npz] [--hpbw 15 25 40 60] [--tilt -16 -8 0 8 16]

- 빔 패턴은 합성 단계에서 곱하므로 경로 목록은 다시 추적하지 않는다.
- 모든 설정에 같은 시드를 쓴다. 사람 위치·회전·호흡·SNR이 설정마다 같고 빔만 다르다.
- 빔이 넓으면 안테나 이득이 줄어든다(이득 ∝ 1/빔폭², 15° 기준). 송신 전력은 모든 설정에서 같다.
- 기울기 t: 가장 바깥 노드를 t도 기울이고 안쪽 노드는 x 위치에 비례해 기울인다.
  양수 = 바깥쪽으로 벌어짐(부채꼴), 음수 = 안쪽으로 모임(교차), 0 = 모두 정면.
- 표본 수를 줄여(학습 6000) 설정 사이 비교에만 쓴다. 결과는 설정마다 ../sweep_*.json에 쌓는다.
"""
import os

for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse
import json
import sys
import time
from functools import partial
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
import rt_sim  # noqa: E402
from radar_sim import RadarConfig, SceneConfig  # noqa: E402


def gen(pool, radar, s0, n, snr_range=(10.0, 40.0)):
    fn = partial(rt_sim.generate_one_rt, radar=radar, snr_range=tuple(snr_range))
    res = list(pool.imap(fn, range(s0, s0 + n), chunksize=32))
    X, Y, P, _, _, S = map(np.stack, zip(*res))
    return dict(X=X, Y=Y, pos=P, snr=S)


def summarize(m):
    sc = m["single_by_cell"]
    return dict(exact=m["exact"], cell_f1=m["cell_f1"], by_k=m["by_k"], by_snr=m["by_snr"],
                single_by_cell=sc, single_mean=float(np.nanmean(sc)),
                single_err_m_median=m.get("single_err_m_median"))


def single_person(scores, d, centers, n_side):
    """1명 표본에서 점수 최대 칸으로 위치를 고를 때의 오차. 칸 수가 달라도 비교할 수 있게 m 단위로 낸다."""
    one = d["Y"].sum(1) == 1
    pred = scores[one].argmax(1)
    true = d["Y"][one].argmax(1)
    err = np.linalg.norm(centers[pred] - d["pos"][one, 0], axis=1)
    cheb = np.maximum(np.abs(pred // n_side - true // n_side), np.abs(pred % n_side - true % n_side))
    return dict(cell_acc=float((pred == true).mean()), within1=float((cheb <= 1).mean()),
                err_mean=float(err.mean()), err_median=float(np.median(err)), err_p90=float(np.percentile(err, 90)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--table", default="table_base.npz")
    ap.add_argument("--hpbw", type=float, nargs="+", default=[15, 25, 40, 60])
    ap.add_argument("--tilt", type=float, nargs="+", default=[-16, -8, 0, 8, 16])
    ap.add_argument("--n-train", type=int, default=6000)
    ap.add_argument("--n-val", type=int, default=1000)
    ap.add_argument("--n-test", type=int, default=2000)
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--rx-el", type=int, default=1, help="노드마다 수신 안테나 수 (1보다 크면 각도 FFT)")
    ap.add_argument("--rx-hpbw", type=float, default=0.0, help="수신 안테나 빔폭 (0 = 송신 빔폭)")
    ap.add_argument("--no-gain-loss", action="store_true", help="빔폭이 넓어도 이득을 15도와 같게 둠")
    ap.add_argument("--snr-shift", type=float, default=0.0, help="SNR 범위(10~40 dB)를 이만큼 올림")
    ap.add_argument("--snr-range", type=float, nargs=2, default=None,
                    help="SNR 범위 [dB]를 직접 지정 (기본 10 40). --snr-shift보다 우선")
    ap.add_argument("--jitter", type=float, default=0.003, help="프레임마다 위상 흔들림 [rad]")
    ap.add_argument("--sidelobe", type=float, default=-25.0, help="부엽 수준 [dB]")
    ap.add_argument("--grid", type=float, default=6.0, help="격자 한 변 [m] (경로 목록과 같아야 함)")
    ap.add_argument("--cells", type=int, default=4, help="격자 한 변의 칸 수 (경로 목록과 같아야 함)")
    ap.add_argument("--out", default=os.path.join(ROOT, "sweep_beam.json"))
    a = ap.parse_args()

    import torch  # noqa: F401  (BLAS 스레드 설정 뒤에 불러온다)
    from baseline import backprojection_scores, projection_matrix
    from train import metrics, oracle_topk, predict, preprocess, train_model
    torch.set_num_threads(4)

    snr_range = a.snr_range or (10.0 + a.snr_shift, 40.0 + a.snr_shift)
    path = os.path.join(HERE, a.table)
    node_x = rt_sim.table_node_x(path)
    res = json.load(open(a.out)) if os.path.exists(a.out) else {}
    c = a.grid / a.cells
    scene = SceneConfig(grid_rows=a.cells, grid_cols=a.cells, cell=c, grid_y0=4.25 - (a.cells - 1) / 2 * c)
    centers = scene.cell_centers()
    p_tr = Pool(4, initializer=rt_sim.init_worker, initargs=(path, "train"))
    p_te = Pool(4, initializer=rt_sim.init_worker, initargs=(path, "test"))
    for hpbw in a.hpbw:
        for tilt in a.tilt:
            key = ("4n_" if "_4n" in a.table else "") + (f"cells{a.cells}_" if a.cells != 4 else "") + (f"grid{a.grid:g}_" if a.grid != 6.0 else "") \
                + f"hpbw{hpbw:g}_tilt{tilt:g}" + (f"_rx{a.rx_el}x{a.rx_hpbw:g}" if a.rx_el > 1 else "") \
                + ("_nogainloss" if a.no_gain_loss else "") + (f"_snr{a.snr_shift:+g}" if a.snr_shift and not a.snr_range else "") \
                + (f"_snr{a.snr_range[0]:g}-{a.snr_range[1]:g}" if a.snr_range else "") \
                + (f"_jit{a.jitter:g}" if a.jitter != 0.003 else "") + (f"_sl{a.sidelobe:g}" if a.sidelobe != -25 else "")
            if key in res:
                continue
            t0 = time.time()
            rk = dict(node_x=node_x, node_tilt_deg=rt_sim.fan_tilts(node_x, tilt), beam_hpbw_deg=hpbw,
                      sidelobe_db=a.sidelobe, phase_jitter_rad=a.jitter)
            radar = RadarConfig(n_rx_el=a.rx_el, rx_hpbw_deg=a.rx_hpbw, beam_gain_loss=not a.no_gain_loss, **rk)
            radar_m = RadarConfig(use_bistatic=False, **rk)
            A = radar.n_angle if a.rx_el > 1 else 1        # 경로마다 각도 빈 수 (특징은 경로 x 각도 순서)
            mono = [k * A + q for k, (i, j) in enumerate(radar.paths) if i == j for q in range(A)]
            tr = gen(p_tr, radar, 0, a.n_train, snr_range)
            va = gen(p_tr, radar, 1_000_000, a.n_val, snr_range)
            te = gen(p_te, radar, 2_000_000, a.n_test, snr_range)
            t_gen = time.time() - t0
            r = dict(hpbw=hpbw, tilt=tilt, node_x=node_x, node_tilt=radar.node_tilt_deg, rx_el=a.rx_el,
                     rx_hpbw=a.rx_hpbw or hpbw, gain_loss=not a.no_gain_loss,
                     grid=a.grid, cells=a.cells, table=a.table, snr_shift=a.snr_shift, snr_range=list(snr_range),
                     jitter=a.jitter, sidelobe=a.sidelobe)
            # 역투영은 각도를 쓰지 않는다: 각도 빈 전력을 더해 경로별 전력으로 되돌린다
            Xbp = te["X"].reshape(len(te["X"]), -1, A, *te["X"].shape[2:]).sum(2)
            # (수신 배열이 있으면 역투영 가중치는 송신 빔폭으로 근사한다)
            mono_p = [k for k, (i, j) in enumerate(radar.paths) if i == j]
            for name, sel, rc in [("bp_9path", slice(None), radar_m.__class__(**rk)), ("bp_mono", mono_p, radar_m)]:
                s = backprojection_scores(Xbp[:, sel], projection_matrix(rc, scene))
                r[name] = summarize(metrics(oracle_topk(s, te["Y"]), te["Y"], te["snr"], centers, te["pos"]))
                r[name]["single"] = single_person(s, te, centers, a.cells)
            for name, sel in [("dl_9path", slice(None)), ("dl_mono", mono)]:
                model = train_model(preprocess(tr["X"][:, sel]), tr["Y"], preprocess(va["X"][:, sel]), va["Y"],
                                    a.epochs, seed=0)
                prob = predict(model, preprocess(te["X"][:, sel]))
                r[name] = summarize(metrics((prob > 0.5).astype(np.float32), te["Y"], te["snr"], centers, te["pos"]))
                r[name + "_oracle"] = summarize(metrics(oracle_topk(prob, te["Y"]), te["Y"], te["snr"], centers,
                                                        te["pos"]))
                r[name]["single"] = single_person(prob, te, centers, a.cells)
            r["sec"] = time.time() - t0
            res[key] = r
            json.dump(res, open(a.out, "w"), indent=1, ensure_ascii=False)
            print(f"{key}: CNN9 {r['dl_9path']['exact']:.3f} / 오라클 {r['dl_9path_oracle']['exact']:.3f}, "
                  f"CNN mono {r['dl_mono']['exact']:.3f}, BP9 {r['bp_9path']['exact']:.3f}, "
                  f"1명 평균 {r['dl_9path']['single_mean']:.2f}  (생성 {t_gen:.0f}s, 전체 {r['sec']:.0f}s)", flush=True)
    p_tr.close(); p_te.close()


if __name__ == "__main__":
    main()
