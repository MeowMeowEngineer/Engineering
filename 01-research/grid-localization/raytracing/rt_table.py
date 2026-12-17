"""Sionna RT로 사람 위치별 전파 경로 목록(lookup table)을 만든다 (2단계 방식).

사용법:
  python rt_table.py --variant base  --offsets -0.3 -0.15 0 0.15 0.3 --out table_base.npz
  python rt_table.py --variant shift --offsets -0.2 0 0.2 --out table_shift.npz
  python rt_table.py --nodes -2.25 -0.75 0.75 2.25 --out table_base_4n.npz   # 노드 4개 배치
  python rt_table.py --grid 5 --offsets -0.25 0 0.25 --out table_grid5.npz       # 격자 5 m (칸 1.25 m)
  python rt_table.py --grid 6 --cells 8 --offsets -0.15 0 0.15 --rots 0 90 --out table_c8.npz   # 8x8칸 (0.75 m)

방법
- 사람 몸통(0.4 x 0.25 x 1.7 m 상자) 표면을 약 0.15 m 조각 116개로 나눈다.
- 사람이 없는 교실에서, 노드 3곳(z = 1.2 m)에서 각 조각 중심까지 가는 한 방향 경로를 추적한다
  (정반사 + 벽 투과, 최대 상호작용 3회). 노드->조각과 조각->노드는 상호성으로 같다.
- 사람 반사는 합성 단계(rt_sim.py)에서 조각마다 램버트 산란으로 계산한다:
  송신 노드 i -> 조각 경로와 조각 -> 수신 노드 j 경로를 모든 조합으로 곱한다.
이렇게 하는 이유: Sionna RT의 난반사 경로는 산란점에서 수신기가 직접 보일 때만 완성되므로,
벽 뒤 사람에서 산란해 다시 벽을 통과하는 경로는 대표 경로 몇 개로만 나온다. 15도 빔에서는
대표점 위치에 따라 이득이 수십 dB 흔들려 쓸 수 없었다.

저장(위치 n, 조각 116, 노드 3, 경로 최대 PMAX):
  tau, a, th_t/ph_t(노드에서 출발 각도), th_r/ph_r(조각에서 도착 각도), valid
사람이 없는 교실의 노드 간 경로(정지 환경)도 함께 저장한다.
"""
import argparse
import os
import sys
import time

import numpy as np
import sionna.rt as rt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from classroom_scene import HUMAN_H, build_xml, human_patches  # noqa: E402

NODES_X = (-1.5, 0.0, 1.5)
NODE_Z = 1.2
TX_Z, RX_Z = 1.25, 1.15      # 정지 환경 추적용 (같은 노드의 TX/RX를 위아래 10 cm 띄움)
FREQ = 8.55e9
CELL_X = (-2.25, -0.75, 0.75, 2.25)
CELL_Y = (2.0, 3.5, 5.0, 6.5)
ROTS = (0.0, 45.0, 90.0, 135.0)
PATCH = 0.15
PMAX = 24
BATCH = 10
KW = dict(max_depth=3, refraction=True, specular_reflection=True, diffuse_reflection=False,
          samples_per_src=10 ** 5)


def patch_geometry():
    """로컬 좌표(바닥 중심 원점, 회전 0) 조각 중심, 바깥 법선, 면적, 면 번호.

    면 번호: 0 = 로컬 +y 면, 1 = 로컬 -y 면 (둘 중 하나가 가슴), 2 = 옆면, 3 = 윗면.
    """
    cs, ns, areas, faces = [], [], [], []
    for c, u, v in human_patches(PATCH):
        n = np.cross(u, v)
        n = n / np.linalg.norm(n)
        if n @ (c - np.array([0, 0, HUMAN_H / 2])) < 0:
            n = -n
        cs.append(c); ns.append(n); areas.append(4 * np.linalg.norm(np.cross(u, v)))
        if abs(n[1]) > 0.9:
            faces.append(0 if n[1] > 0 else 1)
        elif abs(n[0]) > 0.9:
            faces.append(2)
        else:
            faces.append(3)
    return np.array(cs), np.array(ns), np.array(areas), np.array(faces, dtype=np.int8)


def rot_z(deg):
    r = np.deg2rad(deg)
    return np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])


def base_scene(variant):
    sc = rt.load_scene_from_string(build_xml([], variant=variant))
    sc.frequency = FREQ
    sc.tx_array = rt.PlanarArray(num_rows=1, num_cols=1, pattern="iso", polarization="V")
    sc.rx_array = rt.PlanarArray(num_rows=1, num_cols=1, pattern="iso", polarization="V")
    return sc


def trace_env(variant):
    sc = base_scene(variant)
    for k, x in enumerate(NODES_X):
        sc.add(rt.Transmitter(f"tx{k}", position=[x, 0, TX_Z]))
        sc.add(rt.Receiver(f"rx{k}", position=[x, 0, RX_Z]))
    p = rt.PathSolver()(sc, max_depth=5, refraction=True, diffuse_reflection=False, samples_per_src=10 ** 6)
    a_re, a_im = p.a
    a = (np.array(a_re) + 1j * np.array(a_im))[:, 0, :, 0, :]
    tau, valid = p.tau.numpy(), p.valid.numpy()
    th_t, ph_t, th_r, ph_r = (x.numpy() for x in (p.theta_t, p.phi_t, p.theta_r, p.phi_r))
    rows = [(i, j, tau[j, i, k], a[j, i, k], th_t[j, i, k], ph_t[j, i, k], th_r[j, i, k], ph_r[j, i, k])
            for j in range(len(NODES_X)) for i in range(len(NODES_X)) for k in range(tau.shape[-1]) if valid[j, i, k]]
    cols = list(zip(*rows))
    names = ["tx", "rx", "tau", "a", "th_t", "ph_t", "th_r", "ph_r"]
    return {f"env_{n}": np.array(c, dtype=(np.complex64 if n == "a" else np.int16 if n in ("tx", "rx") else np.float64))
            for n, c in zip(names, cols)}


def main():
    global NODES_X
    ap = argparse.ArgumentParser()
    ap.add_argument("--variant", default="base")
    ap.add_argument("--offsets", type=float, nargs="+", default=[-0.3, -0.15, 0.0, 0.15, 0.3])
    ap.add_argument("--out", default="table_base.npz")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--nodes", type=float, nargs="+", default=list(NODES_X), help="노드 x 위치 [m]")
    ap.add_argument("--cells", type=int, default=4, help="격자 한 변의 칸 수 (--grid와 함께)")
    ap.add_argument("--rots", type=float, nargs="+", default=list(ROTS), help="사람 방향 [도]")
    ap.add_argument("--grid", type=float, default=0.0,
                    help="격자 한 변 [m] (4x4칸, 교실 중앙 y=4.25 기준). 0이면 6 m(칸 1.5 m)")
    a = ap.parse_args()
    NODES_X = tuple(a.nodes)
    cell_x, cell_y = CELL_X, CELL_Y
    if a.grid:
        n = a.cells
        c = a.grid / n
        cell_x = tuple((k - (n - 1) / 2) * c for k in range(n))
        cell_y = tuple(4.25 + (k - (n - 1) / 2) * c for k in range(n))
    t0 = time.time()

    env = trace_env(a.variant)
    print(f"빈 교실 노드 간 경로 {len(env['env_tau'])}개", flush=True)

    pc, pn, parea, pface = patch_geometry()
    n_patch = len(pc)
    jobs = [(cx + ox, cy + oy, c_i, rot)
            for c_i, (cy, cx) in enumerate([(cy, cx) for cy in cell_y for cx in cell_x])
            for ox in a.offsets for oy in a.offsets for rot in a.rots]
    if a.limit:
        jobs = jobs[:a.limit]
    n = len(jobs)
    shape = (n, n_patch, len(NODES_X), PMAX)
    out = {k: np.zeros(shape, np.float32) for k in ("tau", "th_t", "ph_t", "th_r", "ph_r")}
    out["a"] = np.zeros(shape, np.complex64)
    out["valid"] = np.zeros(shape, bool)
    solver = rt.PathSolver()
    for b0 in range(0, n, BATCH):
        batch = jobs[b0:b0 + BATCH]
        sc = base_scene(a.variant)
        for k, x in enumerate(NODES_X):
            sc.add(rt.Transmitter(f"n{k}", position=[x, 0, NODE_Z]))
        q = 0
        for (x, y, _, rot) in batch:
            R = rot_z(rot)
            for c, nrm in zip(pc, pn):
                sc.add(rt.Receiver(f"p{q}", position=(R @ (c + 0.01 * nrm) + np.array([x, y, 0])).tolist()))
                q += 1
        p = solver(sc, seed=b0, **KW)
        a_re, a_im = p.a
        A = (np.array(a_re) + 1j * np.array(a_im))[:, 0, :, 0, :]          # [rx, node, P]
        V = p.valid.numpy()
        arrs = dict(tau=p.tau.numpy(), th_t=p.theta_t.numpy(), ph_t=p.phi_t.numpy(),
                    th_r=p.theta_r.numpy(), ph_r=p.phi_r.numpy())
        P = A.shape[-1]
        # 경로가 PMAX보다 많으면 진폭이 큰 순서로 PMAX개만 남긴다
        order = np.argsort(-(np.abs(A) * V), axis=-1)[..., :PMAX]
        take = lambda x: np.take_along_axis(x, order, axis=-1)
        A, V = take(A), take(V)
        arrs = {k: take(v) for k, v in arrs.items()}
        npad = PMAX - A.shape[-1]
        pad = lambda x: np.pad(x, [(0, 0), (0, 0), (0, max(npad, 0))])
        for bi in range(len(batch)):
            s = slice(bi * n_patch, (bi + 1) * n_patch)
            out["a"][b0 + bi] = pad(A[s])
            out["valid"][b0 + bi] = pad(V[s])
            for k, v in arrs.items():
                out[k][b0 + bi] = pad(v[s])
        if (b0 // BATCH) % 10 == 0 or b0 + BATCH >= n:
            el = time.time() - t0
            done = min(b0 + BATCH, n)
            print(f"{done}/{n} 위치, 조각-노드당 경로 {V.sum(-1).mean():.1f}개 (최대 {P}), "
                  f"경과 {el / 60:.1f}분, 남은 시간 약 {el / done * (n - done) / 60:.0f}분", flush=True)

    np.savez_compressed(a.out, runs=np.array(jobs, np.float32), patch_c=pc, patch_n=pn, patch_area=parea,
                        patch_face=pface, node_pos=np.array([[x, 0, NODE_Z] for x in NODES_X]),
                        freq=FREQ, variant=a.variant, **out, **env)
    print(f"저장 {a.out}: 위치 {n}개, {(time.time() - t0) / 60:.1f}분", flush=True)


if __name__ == "__main__":
    main()
