"""7 m x 7 m 교실 Mitsuba/Sionna RT 장면 생성.

좌표: x 벽과 평행, y 방 안쪽, z 위. 단위 m. 레이다 노드는 y = 0, z = 1.2.
벽·바닥·천장은 두께를 가진 판(rectangle + slab thickness)으로 두어 투과를 한 번만 계산한다.
"""
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))

WALL_Y = 0.6        # 앞벽(투과 벽) 중심면
WALL_T = 0.2
ROOM_X = 3.5
ROOM_Y1 = 7.7       # 뒷벽
ROOM_H = 3.0


def _rect(name, mat, cx, cy, cz, sx, sy, rot=None):
    """Mitsuba rectangle은 [-1,1]^2 (xy 평면, 법선 +z). scale -> rotate -> translate."""
    r = ""
    if rot:
        axis, ang = rot
        r = f'<rotate {axis}="1" angle="{ang}"/>'
    return f'''  <shape type="rectangle" id="{name}">
    <transform name="to_world"><scale x="{sx / 2}" y="{sy / 2}"/>{r}<translate x="{cx}" y="{cy}" z="{cz}"/></transform>
    <ref id="{mat}" name="bsdf"/>
  </shape>
'''


def _cube(name, mat, cx, cy, cz, sx, sy, sz, rot_z=0.0):
    return f'''  <shape type="cube" id="{name}">
    <transform name="to_world"><scale x="{sx / 2}" y="{sy / 2}" z="{sz / 2}"/><rotate z="1" angle="{rot_z}"/><translate x="{cx}" y="{cy}" z="{cz}"/></transform>
    <ref id="{mat}" name="bsdf"/>
  </shape>
'''


HUMAN_W, HUMAN_D, HUMAN_H = 0.4, 0.25, 1.7   # 몸통 상자: 폭(로컬 x), 두께(로컬 y, 가슴 법선), 키
HUMAN_PATCH = 0.1                             # 사람 표면을 약 0.1 m 조각으로 나눈다


def write_human_ply(path=os.path.join(HERE, "meshes", "human_box.ply"), patch=HUMAN_PATCH):
    """바닥 중심이 원점인 상자를 작은 사각형 조각(삼각형 2개씩)으로 나눈 메시.

    Sionna RT는 같은 삼각형에 닿은 난반사 경로를 하나로 합치므로, 면이 크면 몸 전체가 경로
    몇 개로만 표현되고 그 표본점 위치에 따라 좁은 빔의 이득이 크게 흔들린다.
    """
    W, D, H = HUMAN_W, HUMAN_D, HUMAN_H
    verts, faces = [], []

    def quad_grid(origin, u, v, nu, nv):
        base = len(verts)
        for a in range(nu + 1):
            for b in range(nv + 1):
                verts.append(origin + u * a / nu + v * b / nv)
        for a in range(nu):
            for b in range(nv):
                p0 = base + a * (nv + 1) + b
                p1, p2, p3 = p0 + (nv + 1), p0 + (nv + 1) + 1, p0 + 1
                faces.append((p0, p1, p2)); faces.append((p0, p2, p3))

    n = lambda L: max(1, int(round(L / patch)))
    o = np.array([-W / 2, -D / 2, 0.0])
    ex, ey, ez = np.array([W, 0, 0.]), np.array([0, D, 0.]), np.array([0, 0, H])
    # 각 면의 (u x v)가 바깥을 향하도록 순서를 정한다
    quad_grid(o, ez, ex, n(H), n(W))                 # -y 면
    quad_grid(o + ey, ex, ez, n(W), n(H))            # +y 면
    quad_grid(o, ey, ez, n(D), n(H))                 # -x 면
    quad_grid(o + ex, ez, ey, n(H), n(D))            # +x 면
    quad_grid(o, ex, ey, n(W), n(D))                 # 아랫면
    quad_grid(o + ez, ey, ex, n(D), n(W))            # 윗면
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(f"ply\nformat ascii 1.0\nelement vertex {len(verts)}\nproperty float x\nproperty float y\n"
                f"property float z\nelement face {len(faces)}\nproperty list uchar int vertex_indices\nend_header\n")
        for v in verts:
            f.write(f"{v[0]:.5f} {v[1]:.5f} {v[2]:.5f}\n")
        for t in faces:
            f.write(f"3 {t[0]} {t[1]} {t[2]}\n")
    return path


def human_patches(patch=0.15):
    """바닥 중심 원점 기준 상자 표면 조각 목록: (중심, u 반축, v 반축). u x v 가 바깥 법선."""
    W, D, H = HUMAN_W, HUMAN_D, HUMAN_H
    out = []

    def grid(center, U, V):  # U, V: 면의 전체 변 벡터 (U x V = 바깥 법선 방향)
        nu = max(1, int(round(np.linalg.norm(U) / patch)))
        nv = max(1, int(round(np.linalg.norm(V) / patch)))
        for a in range(nu):
            for b in range(nv):
                c = center + U * ((a + 0.5) / nu - 0.5) + V * ((b + 0.5) / nv - 0.5)
                out.append((c, U / (2 * nu), V / (2 * nv)))

    ex, ey, ez = np.array([W, 0, 0.]), np.array([0, D, 0.]), np.array([0, 0, H])
    zc = np.array([0, 0, H / 2])
    grid(zc + ey / 2, ex, ez)        # +y 면 (ex x ez = -y 이므로 아래에서 부호 보정)
    grid(zc - ey / 2, ez, ex)        # -y 면
    grid(zc + ex / 2, ey, ez)        # +x 면
    grid(zc - ex / 2, ez, ey)        # -x 면
    grid(zc + ez / 2, ex, ey)        # 윗면
    return out


def _human(name, mat, cx, cy, rot_z, patch=0.15):
    """사람을 조각마다 별도 사각형 물체로 만든다.

    Sionna RT는 같은 물체 순서를 거친 난반사 경로를 하나로 합친다. 상자 하나로 두면 몸 전체가
    경로 몇 개로만 표현되고, 그 표본점 위치에 따라 15도 빔 이득이 수십 dB 흔들린다.
    조각을 별도 물체로 두면 조각마다 경로가 생겨 빔 패턴이 몸 위에서 고르게 표본화된다.
    """
    r = np.deg2rad(rot_z)
    R = np.array([[np.cos(r), -np.sin(r), 0], [np.sin(r), np.cos(r), 0], [0, 0, 1]])
    t = np.array([cx, cy, 0.0])
    xml = ""
    for k, (c, u, v) in enumerate(human_patches(patch)):
        n = np.cross(u, v)
        n = n / np.linalg.norm(n)
        if n @ (c - np.array([0, 0, HUMAN_H / 2])) < 0:  # 법선이 바깥을 향하게
            v = -v
            n = -n
        cw, uw, vw, nw = R @ c + t, R @ u, R @ v, R @ n
        M = np.column_stack([uw, vw, nw * 1e-3, cw])  # 사각형 [-1,1]^2 -> 조각
        M = np.vstack([M, [0, 0, 0, 1]])
        mv = " ".join(f"{x:.6f}" for x in M.ravel())
        xml += f'''  <shape type="rectangle" id="{name}_p{k}">
    <transform name="to_world"><matrix value="{mv}"/></transform>
    <ref id="{mat}" name="bsdf"/>
  </shape>
'''
    return xml


def build_xml(people=(), variant="base", human_scatter=0.97):
    """people: [(x, y, 회전각 deg)]. 회전 0도이면 가슴 법선이 +y 또는 -y.

    variant="base" : 앞벽 벽돌 0.2 m, 책상 상판 9개(칸 모서리), 교탁, 오른쪽 벽 유리창
    variant="shift": 앞벽 콘크리트 0.1 m, 책상 위치 변경, 왼쪽 벽 금속 사물함, 창문 없음
        (8.5 GHz ITU 콘크리트는 1회 통과 손실이 약 18 dB/0.1 m. 0.3 m이면 약 53 dB라 신호가 거의 남지 않는다.)
    사람 표면은 대부분 난반사(scattering_coefficient 0.97)로 두어 평평한 상자 면이 거울처럼
    강하게 반사하지 않게 한다(정반사 전력 비율 1 - 0.97^2 = 6%).
    """
    if variant == "base":
        wall_type, wall_t = "brick", WALL_T
    else:
        wall_type, wall_t = "concrete", 0.1
    mats = f'''  <bsdf type="itu-radio-material" id="mat-front"><string name="type" value="{wall_type}"/><float name="thickness" value="{wall_t}"/></bsdf>
  <bsdf type="itu-radio-material" id="mat-concrete"><string name="type" value="concrete"/><float name="thickness" value="0.2"/></bsdf>
  <bsdf type="itu-radio-material" id="mat-wood"><string name="type" value="wood"/><float name="thickness" value="0.03"/></bsdf>
  <bsdf type="itu-radio-material" id="mat-glass"><string name="type" value="glass"/><float name="thickness" value="0.01"/></bsdf>
  <bsdf type="itu-radio-material" id="mat-metal"><string name="type" value="metal"/><float name="thickness" value="0.01"/></bsdf>
  <bsdf type="radio-material" id="mat-human">
    <float name="relative_permittivity" value="38.0"/><float name="conductivity" value="7.0"/>
    <float name="thickness" value="0.3"/><float name="scattering_coefficient" value="{human_scatter}"/>
  </bsdf>
'''
    W = 2 * ROOM_X
    y0 = WALL_Y + WALL_T / 2
    D = ROOM_Y1 - y0
    yc = (y0 + ROOM_Y1) / 2
    shapes = ""
    shapes += _rect("front-wall", "mat-front", 0, WALL_Y, ROOM_H / 2, W + 2, ROOM_H, ("x", 90))
    shapes += _rect("back-wall", "mat-concrete", 0, ROOM_Y1, ROOM_H / 2, W, ROOM_H, ("x", 90))
    shapes += _rect("left-wall", "mat-concrete", -ROOM_X, yc, ROOM_H / 2, ROOM_H, D, ("y", 90))
    shapes += _rect("right-wall", "mat-concrete", ROOM_X, yc, ROOM_H / 2, ROOM_H, D, ("y", 90))
    shapes += _rect("floor", "mat-concrete", 0, yc, 0.0, W, D)
    shapes += _rect("ceiling", "mat-concrete", 0, yc, ROOM_H, W, D)
    k = 0
    if variant == "base":
        shapes += _rect("window", "mat-glass", ROOM_X - 0.02, 4.5, 1.6, 1.2, 3.0, ("y", 90))
        # 책상 상판(0.6 x 0.45 m, 높이 0.72 m)을 칸 경계 교차점에 둔다 -> 칸 안 사람과 겹치지 않음
        for x in (-1.5, 0.0, 1.5):
            for y in (2.75, 4.25, 5.75):
                shapes += _rect(f"desk{k}", "mat-wood", x, y, 0.72, 0.6, 0.45); k += 1
        shapes += _rect("teacher-desk", "mat-wood", 0.0, 7.35, 0.75, 1.2, 0.5)
    else:
        for x in (-1.5, 1.5):
            for y in (2.75, 5.75):
                shapes += _rect(f"desk{k}", "mat-wood", x, y, 0.72, 0.9, 0.5); k += 1
        shapes += _cube("locker", "mat-metal", -ROOM_X + 0.2, 3.5, 0.9, 0.4, 2.4, 1.8)
    for i, (x, y, rot) in enumerate(people):
        shapes += _human(f"human{i}", "mat-human", x, y, rot)
    return f'<scene version="2.1.0">\n{mats}{shapes}</scene>\n'
