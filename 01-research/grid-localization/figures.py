"""그림 생성. 사용법: python figures.py  (results.json, data/test.npz 필요)"""
import json

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle  # noqa: E402

from radar_sim import RadarConfig, SceneConfig, _wall_excess, range_bins  # noqa: E402

plt.rcParams.update({
    "font.family": "WenQuanYi Zen Hei", "font.size": 10, "axes.unicode_minus": False,
    "axes.edgecolor": "#999999", "axes.labelcolor": "#191919", "xtick.color": "#666666",
    "ytick.color": "#666666", "text.color": "#191919", "axes.spines.top": False,
    "axes.spines.right": False, "savefig.dpi": 200, "savefig.bbox": "tight",
})
SERIES = ["#257de0", "#f47230", "#00b894", "#f2a600"]  # 기본 범주 팔레트 1~4번 슬롯
GRID = "#e6e6e6"
TEXT2 = "#666666"


def coverage_db(radar=None, scene=None):
    """칸마다 9경로 중 가장 좋은 경로의 양방향 빔 이득 [dB] (보어사이트 = 0 dB)."""
    from radar_sim import _gain
    radar, scene = radar or RadarConfig(), scene or SceneConfig()
    nodes = np.column_stack([radar.node_x, np.zeros(3)])
    out = []
    for c in scene.cell_centers():
        g = [20 * np.log10(_gain(nodes[i], radar.node_tilt_deg[i], c, radar.beam)
                           * _gain(nodes[j], radar.node_tilt_deg[j], c, radar.beam))
             for i, j in radar.paths]
        out.append(max(g))
    return np.array(out)


def _cell_map(ax, vals, scene, fmt, cmap, vmin, vmax, label):
    half = scene.cell / 2
    centers = scene.cell_centers()
    norm = matplotlib.colors.Normalize(vmin, vmax)
    for k, (c, v) in enumerate(zip(centers, vals)):
        ax.add_patch(Rectangle(c - half, scene.cell, scene.cell, color=cmap(norm(v)), ec="white", lw=2))
        ax.text(*c, fmt(v), ha="center", va="center", fontsize=9,
                color="white" if norm(v) > 0.6 else "#191919")
        ax.text(c[0] - half + 0.1, c[1] + half - 0.1, str(k), fontsize=7, va="top",
                color="#dddddd" if norm(v) > 0.6 else TEXT2)
    ax.set_xlim(-3.5, 3.5); ax.set_ylim(0.7, 7.7); ax.set_aspect("equal")
    ax.set_title(label, fontsize=10)
    ax.set_xlabel("x [m]")


BLUES = matplotlib.colors.LinearSegmentedColormap.from_list(
    "seq", ["#cce3fd", "#84b9f3", "#338ced", "#2370cd", "#0e3d7e"])


def fig_geometry(path="figures/geometry.png"):
    radar, scene = RadarConfig(), SceneConfig()
    centers = scene.cell_centers()
    nodes = np.column_stack([radar.node_x, np.zeros(3)])
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(11, 6.2), gridspec_kw={"width_ratios": [1.15, 1]})
    t, W, yb = 0.2, 3.5, 7.7
    ax.add_patch(Rectangle((-4.2, scene.wall_y), 8.4, t, color="#bbbbbb", lw=0))
    ax.plot([-W, -W, W, W], [scene.wall_y + t, yb, yb, scene.wall_y + t], color="#999999", lw=1.5)
    half = scene.cell / 2
    # 빔(반전력 폭 15도) 부채꼴
    for k, (n, tilt) in enumerate(zip(nodes, radar.node_tilt_deg)):
        a = np.deg2rad(tilt + np.array([-1, 1]) * radar.beam_hpbw_deg / 2)
        R = 8.5
        poly = np.array([n, n + R * np.array([np.sin(a[0]), np.cos(a[0])]),
                         n + R * np.array([np.sin(a[1]), np.cos(a[1])])])
        ax.fill(poly[:, 0], poly[:, 1], color=SERIES[k], alpha=0.12, lw=0)
        ax.plot([], [], color=SERIES[k], lw=6, alpha=0.3, label=f"노드{k + 1} 빔 (15°, {tilt:+.0f}°)")
    for k, c in enumerate(centers):
        ax.add_patch(Rectangle(c - half, scene.cell, scene.cell, fill=False, ec="#cccccc", lw=1))
        ax.text(c[0] - half + 0.08, c[1] + half - 0.12, str(k), fontsize=8, color=TEXT2, va="top")
    ax.plot(nodes[:, 0], nodes[:, 1], "s", ms=9, color="#191919")
    for k, n in enumerate(nodes):
        ax.text(n[0], n[1] - 0.3, f"노드{k + 1}\n(TX/RX)", ha="center", va="top", fontsize=8)
    ax.text(3.6, scene.wall_y + t + 0.12, "벽", fontsize=9, color=TEXT2)
    ax.text(0, yb + 0.15, "교실 7 m × 7 m, 사람 격자 4×4 (1.5 m)", ha="center", fontsize=9, color=TEXT2)
    ax.set_xlim(-4.3, 4.3); ax.set_ylim(-1.0, 8.3); ax.set_aspect("equal")
    ax.set_xlabel("x [m]"); ax.set_ylabel("y [m]")
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, frameon=False, fontsize=8)
    ax.set_title("배치 (노드 1.5 m 간격, 8.3~8.8 GHz)", fontsize=10)
    cov = coverage_db(radar, scene)
    _cell_map(ax2, cov, scene, lambda v: f"{v:.0f} dB", BLUES, -50, 0,
              "칸별 최대 양방향 빔 이득 (9경로 중 최대)")
    fig.savefig(path); plt.close(fig)


def fig_cell_accuracy(path="figures/cell_accuracy.png"):
    res = json.load(open("results.json"))
    scene = SceneConfig()
    items = [("dl_9path", "threshold", "CNN 9경로"), ("dl_mono", "threshold", "CNN 단일상태 3경로"),
             ("bp_9path", "oracle_k", "역투영 9경로 (사람 수 앎)")]
    fig, axes = plt.subplots(1, 3, figsize=(12, 4.4))
    for ax, (m, mode, lab) in zip(axes, items):
        runs = res[m] if isinstance(res[m], list) else [res[m]]
        v = np.mean([r["test"][mode]["single_by_cell"] for r in runs], axis=0)
        _cell_map(ax, v, scene, lambda x: f"{100 * x:.0f}%", BLUES, 0, 1, lab)
    axes[0].set_ylabel("y [m]")
    fig.suptitle("1명일 때 칸별 정답률 (시험 세트, 학습과 같은 환경)", fontsize=11)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


def fig_fingerprint(path="figures/fingerprint.png"):
    """1명 표본 두 개(서로 다른 칸)의 9경로 호흡 에너지 거리 프로파일."""
    d = np.load("data/test.npz")
    radar = RadarConfig()
    _, r = range_bins(radar)
    K = d["Y"].sum(1)
    one = np.where((K == 1) & (d["snr"] > 32))[0]
    cells = d["Y"][one].argmax(1)
    picks = [one[cells == 0][0], one[cells == 7][0]]
    fig, axes = plt.subplots(3, 3, figsize=(8, 6), sharex=True, sharey=True)
    for s, col in zip(picks, SERIES[:2]):
        e = d["X"][s].sum(-1)
        e = 10 * np.log10(e / np.median(e, axis=-1, keepdims=True))  # 경로별 잡음 바닥 대비
        for p, ax in enumerate(axes.flat):
            ax.plot(r, e[p], color=col, lw=1.6)
    for p, ax in enumerate(axes.flat):
        i, j = radar.paths[p]
        ax.set_title(f"TX{i + 1}→RX{j + 1}" + (" (단일상태)" if i == j else ""), fontsize=9)
        ax.grid(color=GRID, lw=0.8); ax.set_axisbelow(True)
        ax.set_ylim(-8, 42)
    for ax in axes[-1]:
        ax.set_xlabel("거리 (경로 길이/2) [m]")
    for ax in axes[:, 0]:
        ax.set_ylabel("호흡 에너지\n(잡음 바닥 대비) [dB]")
    labels = [f"칸 {int(d['Y'][s].argmax())} (x={d['pos'][s, 0, 0]:.1f}, y={d['pos'][s, 0, 1]:.1f} m)" for s in picks]
    fig.legend([plt.Line2D([], [], color=c, lw=2) for c in SERIES[:2]], labels,
               loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 1.03))
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


def _mean(runs, test, mode, key, sub=None):
    vals = []
    for r in runs:
        v = r[test][mode][key]
        vals.append(v[sub] if sub is not None else v)
    return np.mean(vals)


def fig_results(path="figures/results.png"):
    res = json.load(open("results.json"))
    methods = [("dl_9path", "threshold", "CNN 9경로"), ("dl_mono", "threshold", "CNN 단일상태 3경로"),
               ("bp_9path", "oracle_k", "역투영 9경로 (사람 수 앎)"), ("bp_mono", "oracle_k", "역투영 단일상태 (사람 수 앎)")]

    def runs(m):
        return res[m] if isinstance(res[m], list) else [res[m]]

    fig, axes = plt.subplots(1, 3, figsize=(11, 3.6), sharey=True)
    panels = [("by_snr", ["10-20", "20-30", "30-40"], "기준 SNR [dB]", "test"),
              ("by_k", ["0", "1", "2", "3"], "사람 수", "test"),
              (None, ["test", "test_shift"], "", None)]
    w = 0.2
    for ax, (key, cats, xl, test) in zip(axes, panels):
        x = np.arange(len(cats))
        for m_i, (m, mode, lab) in enumerate(methods):
            if key is None:
                ys = [_mean(runs(m), c, mode, "exact") for c in cats]
            else:
                ys = [_mean(runs(m), test, mode, key, c if key == "by_snr" else str(c)) for c in cats]
            ax.bar(x + (m_i - 1.5) * w, ys, w * 0.9, color=SERIES[m_i], label=lab)
        ax.set_xticks(x)
        ax.set_xticklabels(cats if key is not None else ["학습과 같은 환경", "새 벽·방 크기"])
        ax.set_xlabel(xl)
        ax.grid(axis="y", color=GRID, lw=0.8); ax.set_axisbelow(True)
        ax.set_ylim(0, 1)
    axes[0].set_ylabel("완전 일치 정확도\n(16칸 모두 맞힘)")
    axes[0].set_title("SNR별", fontsize=10); axes[1].set_title("사람 수별", fontsize=10)
    axes[2].set_title("환경 변화", fontsize=10)
    axes[1].legend(loc="upper center", bbox_to_anchor=(0.5, -0.2), ncol=4, frameon=False, fontsize=9)
    fig.savefig(path); plt.close(fig)


if __name__ == "__main__":
    fig_geometry()
    fig_fingerprint()
    fig_results()
    fig_cell_accuracy()
