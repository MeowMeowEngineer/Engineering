"""레이트레이싱 그림. 사용법: python rt_figures.py (상위 폴더의 results.json, results_rt.json 필요)"""
import json
import os
import sys

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Rectangle, Polygon  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, ROOT)
from classroom_scene import HUMAN_D, HUMAN_W, ROOM_H, ROOM_X, ROOM_Y1, WALL_T, WALL_Y  # noqa: E402
from figures import BLUES, GRID, SERIES, TEXT2, _cell_map  # noqa: E402  (글꼴·색 설정 공유)
from radar_sim import SceneConfig  # noqa: E402


def trace_example(x=-2.25, y=3.5, rot=0.0):
    """노드 3곳에서 사람 가슴 조각 중심(높이 1.2 m)까지의 경로 꼭짓점."""
    import sionna.rt as rt
    from rt_table import NODE_Z, NODES_X, base_scene
    sc = base_scene("base")
    for k, nx in enumerate(NODES_X):
        sc.add(rt.Transmitter(f"n{k}", position=[nx, 0, NODE_Z]))
    r = np.deg2rad(rot)
    chest = np.array([x, y, 1.2]) + (HUMAN_D / 2 + 0.01) * np.array([np.sin(r), -np.cos(r), 0])
    sc.add(rt.Receiver("chest", position=chest.tolist()))
    p = rt.PathSolver()(sc, max_depth=3, refraction=True, diffuse_reflection=False, samples_per_src=10 ** 5)
    V, I, A = p.vertices.numpy(), p.interactions.numpy(), p.a
    a = np.abs(np.array(A[0]) + 1j * np.array(A[1]))[0, 0, :, 0, :]   # [node, P]
    valid = p.valid.numpy()[0]
    paths = []
    for n in range(3):
        for k in range(V.shape[3]):
            if not valid[n, k]:
                continue
            pts = [np.array([NODES_X[n], 0, NODE_Z])]
            pts += [V[d, 0, n, k] for d in range(V.shape[0]) if I[d, 0, n, k] != 0]
            pts.append(chest)
            paths.append((n, np.array(pts), 20 * np.log10(a[n, k] + 1e-30)))
    return paths, chest


def fig_scene(path=os.path.join(ROOT, "figures", "rt_scene.png")):
    paths, chest = trace_example()
    fig, (ax, ax2) = plt.subplots(1, 2, figsize=(12, 5.6), gridspec_kw={"width_ratios": [1.1, 1]})
    # 평면도
    ax.add_patch(Rectangle((-4.2, WALL_Y - WALL_T / 2), 8.4, WALL_T, color="#c99a7a", lw=0))
    ax.plot([-ROOM_X, -ROOM_X, ROOM_X, ROOM_X], [WALL_Y + WALL_T / 2, ROOM_Y1, ROOM_Y1, WALL_Y + WALL_T / 2],
            color="#999999", lw=2)
    ax.plot([ROOM_X, ROOM_X], [3.9, 5.1], color="#7fc8f8", lw=4)
    for x in (-1.5, 0.0, 1.5):
        for y in (2.75, 4.25, 5.75):
            ax.add_patch(Rectangle((x - 0.3, y - 0.225), 0.6, 0.45, color="#d9b98c", lw=0))
    ax.add_patch(Rectangle((-0.6, 7.1), 1.2, 0.5, color="#d9b98c", lw=0))
    body_y0 = chest[1] + 0.01                      # 가슴 면(레이다 쪽)부터 몸 두께만큼
    ax.add_patch(Rectangle((chest[0] - HUMAN_W / 2, body_y0), HUMAN_W, HUMAN_D, color="#191919", lw=0))
    sc = SceneConfig()
    for c in sc.cell_centers():
        ax.add_patch(Rectangle(c - 0.75, 1.5, 1.5, fill=False, ec="#dddddd", lw=0.8))
    strongest = sorted(paths, key=lambda t: -t[2])[:12]
    for n, pts, db in strongest:
        ax.plot(pts[:, 0], pts[:, 1], color=SERIES[n], lw=1.2, alpha=0.8)
        ax2.plot(pts[:, 1], pts[:, 2], color=SERIES[n], lw=1.2, alpha=0.8)
    for k, nx in enumerate((-1.5, 0.0, 1.5)):
        ax.plot(nx, 0, "s", ms=8, color=SERIES[k])
        ax.plot([], [], color=SERIES[k], lw=2, label=f"노드{k + 1} → 가슴")
    ax.text(3.6, WALL_Y - 0.05, "벽돌 0.2 m", fontsize=8, color=TEXT2, va="top")
    ax.text(ROOM_X + 0.1, 4.5, "유리창", fontsize=8, color=TEXT2, rotation=90, va="center")
    ax.text(0, 7.35, "교탁", fontsize=8, ha="center", va="center")
    ax.set_xlim(-4.3, 4.3); ax.set_ylim(-0.6, 8.0); ax.set_aspect("equal")
    ax.set_xlabel("x [m]"); ax.set_ylabel("y [m]")
    ax.set_title("평면도: 책상(나무), 콘크리트 벽·바닥·천장, 경로 12개(강한 순)", fontsize=10)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.1), ncol=3, frameon=False, fontsize=8)
    # 측면도
    ax2.add_patch(Rectangle((WALL_Y - WALL_T / 2, 0), WALL_T, ROOM_H, color="#c99a7a", lw=0))
    ax2.plot([WALL_Y, ROOM_Y1, ROOM_Y1], [0, 0, ROOM_H], color="#999999", lw=2)
    ax2.plot([WALL_Y, ROOM_Y1], [ROOM_H, ROOM_H], color="#999999", lw=2)
    ax2.add_patch(Rectangle((chest[1] + 0.01, 0), HUMAN_D, 1.7, color="#191919", lw=0))
    ax2.plot(0, 1.2, "s", ms=8, color="#191919")
    ax2.set_xlim(-0.4, 8.0); ax2.set_ylim(-0.2, 3.3); ax2.set_aspect("equal")
    ax2.set_xlabel("y [m]"); ax2.set_ylabel("z [m]")
    ax2.set_title("측면도: 벽 투과 후 바닥·천장 반사 경로", fontsize=10)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


def fig_compare(path=os.path.join(ROOT, "figures", "rt_compare.png")):
    ana = json.load(open(os.path.join(ROOT, "results.json")))
    rtr = json.load(open(os.path.join(ROOT, "results_rt.json")))
    scene = SceneConfig()

    def cell(res, m, mode):
        runs = res[m] if isinstance(res[m], list) else [res[m]]
        return np.mean([r["test"][mode]["single_by_cell"] for r in runs], axis=0)

    fig, axes = plt.subplots(1, 3, figsize=(12, 4.4))
    items = [(ana, "dl_9path", "threshold", "해석 모델, CNN 9경로"),
             (rtr, "dl_9path", "threshold", "레이트레이싱, CNN 9경로"),
             (rtr, "dl_mono", "threshold", "레이트레이싱, CNN 단일상태 3경로")]
    for ax, (res, m, mode, lab) in zip(axes, items):
        _cell_map(ax, cell(res, m, mode), scene, lambda v: f"{100 * v:.0f}%", BLUES, 0, 1, lab)
    axes[0].set_ylabel("y [m]")
    fig.suptitle("1명일 때 칸별 정답률 (시험 세트)", fontsize=11)
    fig.tight_layout(); fig.savefig(path); plt.close(fig)


if __name__ == "__main__":
    fig_scene()
    if os.path.exists(os.path.join(ROOT, "results_rt.json")):
        fig_compare()
