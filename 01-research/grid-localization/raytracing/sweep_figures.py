"""빔 스윕 그림. 사용법: python raytracing/sweep_figures.py (../sweep_beam.json 필요)"""
import json
import os
import sys

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
from figures import BLUES, TEXT2, _cell_map  # noqa: E402
from radar_sim import SceneConfig  # noqa: E402


def load(path):
    res = {k: v for k, v in json.load(open(path)).items() if k.count("_") == 1}   # 기본 설정만 (변형 제외)
    hp = sorted({r["hpbw"] for r in res.values()})
    tl = sorted({r["tilt"] for r in res.values()})
    return res, hp, tl


def grid(res, hp, tl, model, field="exact"):
    G = np.full((len(hp), len(tl)), np.nan)
    for r in res.values():
        G[hp.index(r["hpbw"]), tl.index(r["tilt"])] = r[model][field]
    return G


def fig_heatmap(res, hp, tl, out):
    panels = [("dl_9path", "CNN 9경로 (사람 수 모름)"), ("dl_mono", "CNN 단일상태 3경로 (사람 수 모름)"),
              ("bp_9path", "역투영 9경로 (사람 수 앎)")]
    Gs = [100 * grid(res, hp, tl, m) for m, _ in panels]
    vmin, vmax = np.nanmin(Gs), np.nanmax(Gs)
    fig, axes = plt.subplots(1, 3, figsize=(13, 3.9), constrained_layout=True)
    norm = matplotlib.colors.Normalize(vmin, vmax)
    for ax, G, (_, title) in zip(axes, Gs, panels):
        ax.imshow(G, cmap=BLUES, norm=norm, aspect="auto", origin="lower")
        best = np.unravel_index(np.nanargmax(G), G.shape)
        for i in range(len(hp)):
            for j in range(len(tl)):
                v = G[i, j]
                ax.text(j, i, f"{v:.1f}", ha="center", va="center", fontsize=9,
                        color="white" if norm(v) > 0.6 else "#191919",
                        fontweight="bold" if (i, j) == best else "normal")
        ax.add_patch(Rectangle((best[1] - 0.5, best[0] - 0.5), 1, 1, fill=False, ec="#f47230", lw=2))
        ax.set_xticks(range(len(tl)), [f"{t:+g}°" if t else "0°" for t in tl])
        ax.set_yticks(range(len(hp)), [f"{h:g}°" for h in hp])
        ax.set_xlabel("바깥 노드 기울기  (- 안쪽 교차, + 바깥 부채꼴)")
        ax.set_ylabel("빔폭 (반전력)")
        ax.set_title(title, fontsize=10)
        for s in ax.spines.values():
            s.set_visible(False)
    fig.colorbar(matplotlib.cm.ScalarMappable(norm, BLUES), ax=axes, shrink=0.85, label="완전 일치율 [%]")
    fig.savefig(out)
    print("저장", out)


def _beams(ax, node_x, tilts, hpbw, wall_y=0.5):
    for x, t in zip(node_x, tilts):
        for e in (-hpbw / 2, hpbw / 2):     # 반전력 빔 가장자리
            a = np.deg2rad(t + e)
            ax.plot([x, x + 8 * np.sin(a)], [0, 8 * np.cos(a)], color="#f47230", lw=1, ls="--", alpha=0.8)
        ax.plot(x, 0.0, marker="^", color="#f47230", ms=7)
    ax.add_patch(Rectangle((-3.5, wall_y), 7, 0.2, color="#bbbbbb", lw=0))


def fig_cells(res, keys, labels, out):
    """res: 결과 사전 하나 또는 키별 결과 사전 목록."""
    fig, axes = plt.subplots(1, len(keys), figsize=(3.6 * len(keys), 4.2), constrained_layout=True)
    for n, (ax, k, lab) in enumerate(zip(np.atleast_1d(axes), keys, labels)):
        r = (res[n] if isinstance(res, list) else res)[k]
        L = r.get("grid", 6.0)
        scene = SceneConfig(cell=L / 4, grid_y0=4.25 - 1.5 * L / 4)
        _cell_map(ax, 100 * np.array(r["dl_9path"]["single_by_cell"]), scene, lambda v: f"{v:.0f}", BLUES, 0, 100,
                  f"{lab}\n완전 일치 {100 * r['dl_9path']['exact']:.1f}%")
        _beams(ax, r["node_x"], r["node_tilt"], r["hpbw"])
        ax.set_ylim(-0.3, 7.7); ax.set_xlim(-3.5, 3.5)
        ax.set_yticks([])
    fig.suptitle("1명일 때 칸별 정답률 [%] (CNN 9경로)", fontsize=10, color=TEXT2)
    fig.savefig(out)
    print("저장", out)


def _main():
    res, hp, tl = load(os.path.join(ROOT, "sweep_beam.json"))
    os.makedirs(os.path.join(ROOT, "figures"), exist_ok=True)
    fig_heatmap(res, hp, tl, os.path.join(ROOT, "figures", "sweep_heatmap.png"))
    fig_cells(res, ["hpbw15_tilt-16", "hpbw15_tilt0", "hpbw15_tilt8", "hpbw15_tilt16"],
              ["15°, 안쪽 교차 16°", "15°, 모두 정면", "15°, 바깥 8°", "15°, 바깥 16° (기존)"],
              os.path.join(ROOT, "figures", "sweep_cells.png"))


def fig_grid(paths, out):
    """격자 한 변에 따른 완전 일치율. 행: 해석 모델 / 레이트레이싱, 열: CNN 9경로 / 역투영 9경로."""
    from figures import SERIES
    rows = [(n, json.load(open(p))) for n, p in paths if os.path.exists(p)]
    fig, axes = plt.subplots(len(rows), 2, figsize=(9.5, 3.3 * len(rows)), sharex=True, sharey=True,
                             constrained_layout=True, squeeze=False)
    for (rname, res), axr in zip(rows, axes):
        for ax, (model, mname) in zip(axr, [("dl_9path", "CNN 9경로 (사람 수 모름)"),
                                             ("bp_9path", "역투영 9경로 (사람 수 앎)")]):
            for k, tilt in enumerate([0, 8, 16]):
                pts = sorted((r.get("grid", 6.0), 100 * r[model]["exact"]) for r in res.values()
                             if r["tilt"] == tilt and r.get("hpbw", 15) == 15 and model in r)
                if not pts:
                    continue
                x, y = zip(*pts)
                ax.plot(x, y, marker="o", color=SERIES[k], lw=2, ms=5, label=f"바깥 노드 {tilt}°")
                ax.annotate(f"{y[0]:.1f}", (x[0], y[0]), xytext=(7, 0), textcoords="offset points",
                            ha="left", va="center", fontsize=8, color=SERIES[k])
            ax.set_title(f"{rname}: {mname}", fontsize=10)
            ax.grid(axis="y", color="#e6e6e6", lw=0.8)
    axes[0, 0].set_xticks([6, 5.5, 5, 4.5, 4])
    axes[0, 0].set_xlim(6.2, 3.75)   # 공유 축: 한 번만 뒤집는다 (왼쪽 6 m -> 오른쪽 4 m)
    for ax in axes[-1]:
        ax.set_xlabel("격자 한 변 [m]  (4x4칸, 칸 = 한 변/4)")
    for ax in axes[:, 0]:
        ax.set_ylabel("완전 일치율 [%]")
    axes[0, 0].legend(frameon=False, fontsize=8)
    fig.savefig(out)
    print("저장", out)



LEVERS = [  # (파일, 키, 이름, 하드웨어를 바꾸는지)
    ("sweep_beam.json", "hpbw15_tilt16", "기존: 노드 3개, 15°, 바깥 16°"),
    ("sweep_beam.json", "hpbw15_tilt8", "기울기만 바꿈: 바깥 8°"),
    ("sweep_mimo.json", "hpbw15_tilt16_rx4x60", "노드마다 수신 안테나 4개 (각도 FFT)"),
    ("sweep_grid.json", "grid4_hpbw15_tilt0", "격자를 4 m로 줄임 (칸 1.0 m), 정면"),
    ("sweep_beam.json", "hpbw15_tilt8_snr+10", "SNR 10 dB 향상, 바깥 8°"),
    ("sweep_4n.json", "hpbw15_tilt0", "노드 4개 (열마다 1개), 15°, 정면"),
    ("sweep_beam.json", "hpbw60_tilt0_nogainloss", "60° 빔, 이득은 15°와 같다고 가정"),
    ("sweep_4n.json", "hpbw15_tilt0_snr+10", "노드 4개 + SNR 10 dB 향상"),
]


def fig_levers(out):
    """정확도를 올리는 방법별 완전 일치율 (CNN 9경로, 사람 수 모름, 학습 6000개)."""
    from figures import SERIES
    rows = []
    for f, k, name in LEVERS:
        p = os.path.join(ROOT, f)
        if os.path.exists(p) and k in (res := json.load(open(p))):
            rows.append((name, 100 * res[k]["dl_9path"]["exact"], 100 * res[k]["bp_9path"]["exact"]))
    rows.sort(key=lambda r: r[1])
    fig, ax = plt.subplots(figsize=(8.5, 0.5 * len(rows) + 1.2), constrained_layout=True)
    y = np.arange(len(rows))
    base = rows[[r[0] for r in rows].index(LEVERS[0][2])][1] if any(r[0] == LEVERS[0][2] for r in rows) else None
    ax.barh(y + 0.18, [r[1] for r in rows], height=0.34, color=SERIES[0], label="CNN 전체 경로 (사람 수 모름)")
    ax.barh(y - 0.18, [r[2] for r in rows], height=0.34, color="#b0b0b0", label="역투영 전체 경로 (사람 수 앎)")
    for i, r in enumerate(rows):
        ax.text(r[1] + 0.8, i + 0.18, f"{r[1]:.1f}", va="center", fontsize=8, color=SERIES[0])
        ax.text(r[2] + 0.8, i - 0.18, f"{r[2]:.1f}", va="center", fontsize=8, color=TEXT2)
    ax.set_yticks(y, [r[0] for r in rows])
    if base is not None:
        ax.axvline(base, color=SERIES[1], lw=1, ls="--")
    ax.set_xlabel("완전 일치율 [%] (16칸 전부 맞힌 표본 비율)")
    ax.legend(frameon=False, fontsize=8, loc="lower right")
    ax.grid(axis="x", color="#e6e6e6", lw=0.8)
    ax.set_axisbelow(True)
    fig.savefig(out)
    print("저장", out)



def fig_hw(out):
    """실제 장비 SNR(2 dBm, 21 dBi)에서 같은 교실과 벽이 바뀐 교실의 1명 칸별 정답률 (본 실험 규모)."""
    r = json.load(open(os.path.join(ROOT, "results_rt_hw.json")))
    res = {}
    for tn in ("test", "test_shift"):
        runs = [x[tn]["threshold"] for x in r["dl_9path"]]
        res[tn] = dict(hpbw=15, node_x=(-1.5, 0.0, 1.5), node_tilt=(-16.0, 0.0, 16.0),
                       dl_9path=dict(single_by_cell=list(np.mean([x["single_by_cell"] for x in runs], 0)),
                                     exact=float(np.mean([x["exact"] for x in runs]))))
    fig_cells(res, ["test", "test_shift"], ["같은 교실 (벽돌 0.2 m)", "벽이 바뀐 교실 (콘크리트 0.1 m)"], out)



def fig_density(out):
    """같은 6 m 격자를 더 잘게 나눌 때의 정확도와 1명 위치 오차 (장비 SNR, 기존 배치)."""
    from figures import SERIES
    res = sorted(json.load(open(os.path.join(ROOT, "sweep_cells.json"))).values(), key=lambda r: r["cells"])
    big = os.path.join(ROOT, "sweep_cells_24k.json")
    big = list(json.load(open(big)).values()) if os.path.exists(big) else []
    c = np.array([6 / r["cells"] for r in res])
    lab = [f"{r['cells']}x{r['cells']}\n{6 / r['cells']:.2f} m" for r in res]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 4.0), constrained_layout=True)
    series = [("완전 일치 (사람 수 모름)", [r["dl_9path"]["exact"] for r in res], SERIES[0]),
              ("1명: 칸 정답", [r["dl_9path"]["single"]["cell_acc"] for r in res], SERIES[1]),
              ("1명: 1칸 이내", [r["dl_9path"]["single"]["within1"] for r in res], SERIES[2])]
    for name, v, col in series:
        a1.plot(c, 100 * np.array(v), marker="o", color=col, lw=2, ms=5, label=name)
    for b in big:
        cb = 6 / b["cells"]
        for v, col in [(b["dl_9path"]["exact"], SERIES[0]), (b["dl_9path"]["single"]["cell_acc"], SERIES[1])]:
            a1.plot([cb], [100 * v], marker="D", color=col, ms=7, mfc="white", mew=2)
        a1.annotate("학습 4배", (cb, 100 * b["dl_9path"]["exact"]), xytext=(8, 0), textcoords="offset points",
                    va="center", fontsize=8, color=SERIES[0])
    a1.set_ylabel("[%]"); a1.set_ylim(0, 103)
    a1.legend(frameon=False, fontsize=8, loc="lower left")
    a1.set_title("정확도 (CNN 9경로)", fontsize=10)
    floor = 0.2 * c * (4 + 4 * np.sqrt(2)) / 9          # 칸 중심을 정확히 맞혀도 남는 오차 (칸 안 위치 ±0.2칸)
    a2.plot(c, [r["dl_9path"]["single"]["err_mean"] for r in res], marker="o", color=SERIES[0], lw=2, ms=5,
            label="CNN 9경로")
    a2.plot(c, [r["bp_9path"]["single"]["err_mean"] for r in res], marker="o", color="#999999", lw=2, ms=5,
            label="역투영 9경로")
    a2.plot(c, floor, ls="--", color=SERIES[1], lw=1.5, label="칸을 모두 맞힐 때의 오차")
    for b in big:
        a2.plot([6 / b["cells"]], [b["dl_9path"]["single"]["err_mean"]], marker="D", color=SERIES[0], ms=7,
                mfc="white", mew=2, label="CNN, 학습 4배")
    a2.set_ylabel("1명 위치 오차 평균 [m]"); a2.set_ylim(0, None)
    a2.legend(frameon=False, fontsize=8)
    a2.set_title("1명 위치 오차 (예측 칸 중심 - 실제 위치)", fontsize=10)
    for ax in (a1, a2):
        ax.set_xticks(c, lab); ax.set_xlim(1.6, 0.4)
        ax.set_xlabel("칸 수 (칸 한 변)")
        ax.grid(axis="y", color="#e6e6e6", lw=0.8); ax.set_axisbelow(True)
    fig.savefig(out)
    print("저장", out)


if __name__ == "__main__":
    if os.path.exists(os.path.join(ROOT, "sweep_cells.json")):
        fig_density(os.path.join(ROOT, "figures", "density.png"))
    if os.path.exists(os.path.join(ROOT, "results_rt_hw.json")):
        fig_hw(os.path.join(ROOT, "figures", "hw_cells.png"))
    fig_levers(os.path.join(ROOT, "figures", "levers.png"))
    J = lambda f: json.load(open(os.path.join(ROOT, f)))  # noqa: E731
    if os.path.exists(os.path.join(ROOT, "sweep_4n.json")) and os.path.exists(os.path.join(ROOT, "sweep_grid.json")):
        fig_cells([J("sweep_beam.json"), J("sweep_4n.json"), J("sweep_grid.json")],
                  ["hpbw15_tilt16", "hpbw15_tilt0", "grid4_hpbw15_tilt0"],
                  ["기존: 노드 3개, 바깥 16°", "노드 4개, 정면", "노드 3개, 정면, 격자 4 m"],
                  os.path.join(ROOT, "figures", "layout_cells.png"))
    _main()
    fig_grid([("해석 모델", os.path.join(ROOT, "sweep_grid_analytic.json")),
              ("레이트레이싱", os.path.join(ROOT, "sweep_grid.json"))],
             os.path.join(ROOT, "figures", "sweep_grid.png"))
