"""7 m x 7 m 교실 Mitsuba/Sionna RT 장면 생성.

좌표: x 벽과 평행, y 방 안쪽, z 위. 단위 m. 레이다 노드는 y = 0, z = 1.2.
벽·바닥·천장은 두께를 가진 판(rectangle + slab thickness)으로 두어 투과를 한 번만 계산한다.
"""
import os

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


def _cube(name, mat, cx, cy, cz, sx, sy, sz):
    return f'''  <shape type="cube" id="{name}">
    <transform name="to_world"><scale x="{sx / 2}" y="{sy / 2}" z="{sz / 2}"/><translate x="{cx}" y="{cy}" z="{cz}"/></transform>
    <ref id="{mat}" name="bsdf"/>
  </shape>
'''


def build_xml(people=(), desks=True, wall_type="brick", wall_t=WALL_T, human_scatter=0.6):
    """people: [(x, y)] 사람 위치. 반환: XML 문자열."""
    mats = f'''  <bsdf type="itu-radio-material" id="mat-front"><string name="type" value="{wall_type}"/><float name="thickness" value="{wall_t}"/></bsdf>
  <bsdf type="itu-radio-material" id="mat-concrete"><string name="type" value="concrete"/><float name="thickness" value="0.2"/></bsdf>
  <bsdf type="itu-radio-material" id="mat-wood"><string name="type" value="wood"/><float name="thickness" value="0.03"/></bsdf>
  <bsdf type="itu-radio-material" id="mat-glass"><string name="type" value="glass"/><float name="thickness" value="0.01"/></bsdf>
  <bsdf type="radio-material" id="mat-human">
    <float name="relative_permittivity" value="38.0"/><float name="conductivity" value="7.0"/>
    <float name="thickness" value="0.3"/><float name="scattering_coefficient" value="{human_scatter}"/>
  </bsdf>
'''
    cx = 0.0
    W = 2 * ROOM_X
    D = ROOM_Y1 - (WALL_Y + WALL_T / 2)
    yc = (WALL_Y + WALL_T / 2 + ROOM_Y1) / 2
    shapes = ""
    # 앞벽: 법선을 y 방향으로 (x축 기준 90도 회전). 벽 앞 레이다 쪽 공간까지 넓게.
    shapes += _rect("front-wall", "mat-front", cx, WALL_Y, ROOM_H / 2, W + 2, ROOM_H, ("x", 90))
    shapes += _rect("back-wall", "mat-concrete", cx, ROOM_Y1, ROOM_H / 2, W, ROOM_H, ("x", 90))
    shapes += _rect("left-wall", "mat-concrete", -ROOM_X, yc, ROOM_H / 2, ROOM_H, D, ("y", 90))
    shapes += _rect("right-wall", "mat-concrete", ROOM_X, yc, ROOM_H / 2, ROOM_H, D, ("y", 90))
    shapes += _rect("floor", "mat-concrete", cx, yc, 0.0, W, D)
    shapes += _rect("ceiling", "mat-concrete", cx, yc, ROOM_H, W, D)
    # 칠판 쪽 유리창 (오른쪽 벽 일부)
    shapes += _rect("window", "mat-glass", ROOM_X - 0.02, 4.5, 1.6, 1.2, 3.0, ("y", 90))
    if desks:  # 책상 4열 x 4줄, 상판만 (0.6 x 0.45 m, 높이 0.72 m), 칸 사이 통로에 배치
        k = 0
        for x in (-2.6, -1.1, 0.4, 1.9):
            for y in (2.6, 4.1, 5.6, 7.0):
                shapes += _rect(f"desk{k}", "mat-wood", x, y, 0.72, 0.6, 0.45)
                k += 1
    for i, (x, y) in enumerate(people):  # 서 있는 사람: 몸통 0.4 x 0.25 x 1.7 m 상자
        shapes += _cube(f"human{i}", "mat-human", x, y, 0.85, 0.4, 0.25, 1.7)
    return f'<scene version="2.1.0">\n{mats}{shapes}</scene>\n'
