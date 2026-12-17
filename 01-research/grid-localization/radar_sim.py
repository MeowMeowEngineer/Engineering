"""분산 FMCW 레이다(3T3R) 벽 투과 호흡 신호 시뮬레이터.

8.3~8.8 GHz, 빔폭 15도 고정 빔. 노드 3개가 1.5 m 간격으로 벽 앞에 놓이고, 각 노드는 송신(TX) 1개와 수신(RX) 1개를 가진다.
노드가 차례로 송신하고 세 노드가 모두 수신하면 TX-RX 조합 9개가 나온다.
  - 단일상태(monostatic) 경로: (0,0) (1,1) (2,2)
  - 이중상태(bistatic) 경로: 나머지 6개. 노드가 LO/클럭을 공유한다고 가정한다.

격자 칸에 선 사람이 숨을 쉬면 가슴 변위가 경로 길이를 바꾸고, 그 변화가 각 경로의
특정 거리 빈에서 호흡 주파수(0.1~0.8 Hz) 위상 변조로 나타난다. 칸마다 9개 경로에서
호흡이 나타나는 거리 빈과 세기의 조합이 다르므로, 이 조합을 칸의 신호 패턴으로 쓴다.

좌표: x는 벽과 평행, y는 레이다에서 방 안쪽 방향. 단위는 m.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

C = 3e8


@dataclass
class RadarConfig:
    fc: float = 8.55e9           # 8.3~8.8 GHz 중심
    bw: float = 0.5e9            # 대역폭 500 MHz -> 거리 분해능 c/2B = 30 cm
    n_samples: int = 64          # 첩당 IF 샘플 수 (복소) -> 최대 거리 빈 32개 = 9.6 m
    frame_rate: float = 10.0     # 첩(프레임) 반복률 [Hz]
    n_frames: int = 128          # 12.8 s 관측
    node_x: tuple = (-1.5, 0.0, 1.5)   # 3T3R, 1.5 m 간격
    node_y: float = 0.0
    node_tilt_deg: tuple = (-16.0, 0.0, 16.0)  # 고정 빔 부채꼴: 바깥 노드를 바깥쪽으로 16도
    beam_hpbw_deg: float = 15.0  # 반전력 빔폭 (가우시안 주엽)
    sidelobe_db: float = -25.0   # 주엽 밖 평균 부엽 수준 (전력, 가정값)
    use_bistatic: bool = True    # False면 단일상태 3경로만 사용
    range_crop: tuple = (1.3, 9.2)     # 특징으로 쓸 (경로 길이/2) 구간 [m]. 1.3 m 미만은 벽 반사 누설
    breath_band: tuple = (0.1, 0.8)    # 호흡 대역 [Hz]
    n_rx_el: int = 1             # 레이트레이싱 전용: 노드마다 수신 안테나 수 (x축 배열, 각도 FFT)
    rx_el_spacing: float = 0.5   # 수신 안테나 간격 [파장]
    rx_hpbw_deg: float = 0.0     # 수신 안테나 빔폭. 0이면 송신 빔폭과 같음
    n_angle: int = 8             # 각도 FFT 점 수 (n_rx_el > 1일 때)
    phase_jitter_rad: float = 0.003  # 레이트레이싱 전용: 프레임마다 공통 위상 흔들림 [rad, 표준편차]
    beam_gain_loss: bool = True  # 레이트레이싱 전용: False면 빔폭이 넓어도 안테나 이득을 15도와 같게 둠 (SNR 효과 분리용)

    @property
    def beam(self):
        return (self.beam_hpbw_deg, self.sidelobe_db)

    @property
    def lam(self):
        return C / self.fc

    @property
    def dr(self):
        return C / (2 * self.bw)

    @property
    def paths(self):
        n = len(self.node_x)
        if self.use_bistatic:
            return [(i, j) for i in range(n) for j in range(n)]
        return [(i, i) for i in range(n)]


@dataclass
class SceneConfig:
    wall_y: float = 0.5           # 벽 앞면 위치
    wall_thick: tuple = (0.15, 0.25)
    eps_r: tuple = (4.0, 7.0)     # 콘크리트/벽돌 범위
    wall_loss_db: tuple = (8.0, 14.0)  # 벽 1회 통과 손실 (X밴드, 벽돌·블록 가정)
    # 7 m x 7 m 교실. 벽 안쪽 면(y ~ 0.7 m)부터 뒷벽(y ~ 7.7 m)까지.
    grid_rows: int = 4
    grid_cols: int = 4
    cell: float = 1.5             # 칸 간격 [m] -> 4x4 = 16칸, 칸 중심 x = ±0.75, ±2.25
    grid_y0: float = 2.0          # 첫 줄(벽 쪽) 칸 중심의 y. 줄 중심 y = 2.0, 3.5, 5.0, 6.5
    jitter: float = 0.35          # 칸 중심에서 사람 위치 흔들림 (균등, ±)
    room_half_width: tuple = (3.3, 3.7)
    back_wall_extra: tuple = (1.0, 1.4)  # 마지막 줄 중심에서 뒷벽까지 거리
    multipath_coef: tuple = (0.15, 0.45)
    n_clutter: tuple = (4, 10)
    snr_db: tuple = (10.0, 40.0)  # 3 m 단일상태, 이득 1, 벽 없는 1 m^2 표적 기준 IF 샘플당 SNR
    person_probs: tuple = (0.1, 0.4, 0.3, 0.2)  # 0,1,2,3명 확률

    def cell_centers(self):
        xs = (np.arange(self.grid_cols) - (self.grid_cols - 1) / 2) * self.cell
        ys = self.grid_y0 + np.arange(self.grid_rows) * self.cell
        return np.array([(x, y) for y in ys for x in xs])  # 행 우선: 0~2 첫 줄(벽 쪽)


def shifted_scene() -> SceneConfig:
    """학습에 없던 환경: 더 두껍고 유전율 높은 벽, 다른 방 크기."""
    return SceneConfig(wall_thick=(0.28, 0.35), eps_r=(8.0, 10.0), wall_loss_db=(14.0, 18.0),
                       room_half_width=(3.8, 4.5), back_wall_extra=(1.6, 2.2),
                       multipath_coef=(0.3, 0.55))


# ---------------------------------------------------------------- 기하 ----

def _wall_excess(src, dst, wall_y, t, eps):
    """src-dst 직선 경로가 두께 t, 유전율 eps 벽을 지날 때 늘어나는 광학 경로 길이."""
    d = dst - src
    L = np.linalg.norm(d, axis=-1)
    cos_i = np.abs(d[..., 1]) / np.maximum(L, 1e-9)
    sin2 = 1.0 - cos_i ** 2
    crosses = ((src[..., 1] - wall_y) * (dst[..., 1] - wall_y) < 0)
    return crosses * t * (np.sqrt(eps - sin2) - cos_i), crosses


def _gain(node_xy, tilt_deg, target, beam):
    """진폭 이득. beam = (반전력 빔폭[deg], 부엽 수준[dB]). 가우시안 주엽 + 일정 부엽 바닥."""
    hpbw, sl = beam
    d = target - node_xy
    ang = np.degrees(np.arctan2(d[..., 0], d[..., 1])) - tilt_deg  # 보어사이트 = +y
    power = np.exp(-4 * np.log(2) * ang ** 2 / hpbw ** 2)
    # 빔이 넓으면 안테나 이득이 줄어든다 (펜슬 빔 가정: 전력 이득 ~ 1/빔폭^2, 15도일 때 1)
    return (15.0 / hpbw) * np.sqrt(np.maximum(power, 10 ** (sl / 10)))


def _leg(node, tilt, pts, scene_p, beam):
    """노드에서 점까지 한쪽 경로: (길이+벽 초과길이, 진폭계수)."""
    L = np.linalg.norm(pts - node, axis=-1)
    ex, crosses = _wall_excess(node, pts, scene_p["wall_y"], scene_p["t"], scene_p["eps"])
    amp = _gain(node, tilt, pts, beam) / np.maximum(L, 0.3)
    amp = amp * np.where(crosses, scene_p["wall_amp"], 1.0)
    return L + ex, amp


# ------------------------------------------------------------- 장면 생성 ----

def sample_scene(rng: np.random.Generator, scene: SceneConfig):
    centers = scene.cell_centers()
    n_cells = len(centers)
    k = rng.choice(len(scene.person_probs), p=scene.person_probs)
    # 서로 다른 칸에 배치하고, 흔들림 뒤 사람 간 거리가 0.45 m 이상이 되게 한다
    for _ in range(50):
        cells = rng.choice(n_cells, size=k, replace=False)
        pos = centers[cells] + rng.uniform(-scene.jitter, scene.jitter, size=(k, 2))
        if k < 2 or min(np.linalg.norm(pos[a] - pos[b])
                        for a in range(k) for b in range(a + 1, k)) > 0.45:
            break
    people = []
    for c, p in zip(cells, pos):
        face = rng.uniform(-np.pi, np.pi)  # 바라보는 방향 (0 = -y, 즉 레이다 쪽)
        people.append(dict(
            cell=int(c), pos=p,
            face=np.array([np.sin(face), -np.cos(face)]),
            f_br=rng.uniform(0.18, 0.45),          # 호흡수 11~27회/분
            a_br=rng.uniform(2e-3, 6e-3),          # 가슴 변위 진폭
            phase=rng.uniform(0, 2 * np.pi),
            irregular=rng.uniform(0.0, 0.3),       # 2차 고조파 비율
            sway=rng.uniform(0.3e-3, 1.5e-3),      # 몸 흔들림 (랜덤워크) 크기
            rcs=rng.uniform(0.5, 1.5),
        ))
    eps = rng.uniform(*scene.eps_r)
    t = rng.uniform(*scene.wall_thick)
    loss_db = rng.uniform(*scene.wall_loss_db)
    W = rng.uniform(*scene.room_half_width)
    yb = centers[:, 1].max() + rng.uniform(*scene.back_wall_extra)
    n_cl = rng.integers(*scene.n_clutter, endpoint=True)
    clutter = np.column_stack([rng.uniform(-W, W, n_cl),
                               rng.uniform(scene.wall_y + t + 0.2, yb, n_cl)])
    label = np.zeros(n_cells, dtype=np.float32)
    label[[p["cell"] for p in people]] = 1.0
    return dict(people=people, label=label, wall_y=scene.wall_y, t=t, eps=eps,
                wall_amp=10 ** (-loss_db / 20), W=W, yb=yb, clutter=clutter,
                clutter_rcs=rng.uniform(0.5, 4.0, n_cl),
                rho=rng.uniform(*scene.multipath_coef),
                snr_db=rng.uniform(*scene.snr_db))


def _mirrors(pts, W, yb):
    """좌우 벽, 뒷벽에 대한 거울상 점 (1회 반사 다중경로용)."""
    m1 = pts.copy(); m1[..., 0] = 2 * W - pts[..., 0]
    m2 = pts.copy(); m2[..., 0] = -2 * W - pts[..., 0]
    m3 = pts.copy(); m3[..., 1] = 2 * yb - pts[..., 1]
    return [m1, m2, m3]


def _hann_periodic(N):
    return 0.5 - 0.5 * np.cos(2 * np.pi * np.arange(N) / N)


def _hann_tone(delta, N):
    """주기 Hann 창을 씌운 톤 exp(j 2 pi k n / N)의 FFT 값, delta = k - 빈 번호.

    G(d) = sum_n exp(j 2 pi d n / N) = sin(pi d)/sin(pi d / N) * exp(j pi d (N-1)/N) 이고
    결과는 0.5 G(d) - 0.25 G(d+1) - 0.25 G(d-1). 세 항의 분자 sin(pi d)를 공유해 계산한다.
    """
    d = np.asarray(delta, dtype=np.float64) + 1e-6  # 정수 d에서 0/0 회피
    e = np.exp(1j * np.pi * (N - 1) / N)
    core = np.sin(np.pi * d) * np.exp(1j * np.pi * d * (N - 1) / N)
    return core * (0.5 / np.sin(np.pi * d / N) + 0.25 * e / np.sin(np.pi * (d + 1) / N)
                   + 0.25 / e / np.sin(np.pi * (d - 1) / N))


# ---------------------------------------------------------- 신호 합성 ----

def simulate(scene_p, radar: RadarConfig, rng: np.random.Generator):
    """반환: 복소 거리 프로파일 [경로, 거리빈, 프레임]."""
    N, M = radar.n_samples, radar.n_frames
    t_slow = np.arange(M) / radar.frame_rate
    nodes = np.column_stack([radar.node_x, np.full(len(radar.node_x), radar.node_y)])
    tilts = radar.node_tilt_deg

    # 산란점 목록: 각 산란점은 프레임별 위치 [M,2]와 진폭을 가진다 (진폭은 경로에 따라 달라짐)
    scatterers = []  # (pts[M,2], base_amp, facing or None)
    for p in people_iter(scene_p):
        br = p["a_br"] * (np.sin(2 * np.pi * p["f_br"] * t_slow + p["phase"])
                          + p["irregular"] * np.sin(4 * np.pi * p["f_br"] * t_slow + 2 * p["phase"]))
        sway = np.cumsum(rng.normal(0, 1, (M, 2)), axis=0)
        sway = (sway - sway.mean(0)) / (np.abs(sway).max() + 1e-9) * p["sway"]
        # 앞가슴(크게 움직임), 등(작게), 몸통 양옆(거의 정지) 산란점
        side = np.array([-p["face"][1], p["face"][0]])
        parts = [(0.12, 1.0, 1.0), (-0.12, 0.3, 0.6), (0.0, 0.05, 0.5)]
        for off, mv, a in parts:
            for s in ([0.0] if off != 0.0 else [-0.18, 0.18]):
                base = p["pos"] + off * p["face"] + s * side
                pts = base + sway + (mv * br)[:, None] * p["face"]
                scatterers.append((pts, a * np.sqrt(p["rcs"]), p["face"] if off > 0 else None, True))
    for c, r in zip(scene_p["clutter"], scene_p["clutter_rcs"]):
        drift = 1 + 0.01 * np.cumsum(rng.normal(0, 0.1, M)) / np.sqrt(M)
        scatterers.append((np.repeat(c[None], M, 0), np.sqrt(r) * drift, None, False))

    sp = scene_p
    ref_amp = 1.0 / 3.0 ** 2  # 3 m 단일상태, 이득 1 기준
    noise_sigma = ref_amp / np.sqrt(2) * 10 ** (-sp["snr_db"] / 20)

    out = []
    PAD = 5
    offs = np.arange(-PAD, PAD + 1)
    rows = np.arange(M)[:, None]
    for (i, j) in radar.paths:
        tx, rx = nodes[i], nodes[j]
        # 거리 영역에서 바로 합성: Hann 창을 씌운 비트 톤의 FFT를 해석식으로 계산하고,
        # 톤 위치 주변 ±PAD 빈만 더한다 (그 밖 부엽은 -70 dB 이하라 무시).
        acc = np.zeros((M, N + 2 * PAD + 1), dtype=np.complex64)

        def add(L, A):  # L, A: [M]
            k = (L / 2) / radar.dr
            ph = 2 * np.pi * L / radar.lam
            base = np.rint(k).astype(int)
            m = base[:, None] + offs
            delta = k[:, None] - m
            val = (A * np.exp(1j * ph))[:, None] * _hann_tone(delta, N)
            acc[rows, np.clip(m, -PAD, N - 1 + PAD) + PAD] += val.astype(np.complex64)

        for pts, a, face, is_person in scatterers:
            a = np.broadcast_to(a, (M,))
            Lt, At = _leg(tx, tilts[i], pts, sp, radar.beam)
            Lr, Ar = _leg(rx, tilts[j], pts, sp, radar.beam)
            asp = 1.0
            if face is not None:  # 앞가슴은 레이다 쪽을 볼 때 강하게 반사
                et = (tx - pts[0]) / np.linalg.norm(tx - pts[0])
                er = (rx - pts[0]) / np.linalg.norm(rx - pts[0])
                asp = 0.25 + 0.75 * np.sqrt(np.clip(face @ et, 0, 1) * np.clip(face @ er, 0, 1))
            add(Lt + Lr, a * At * Ar * asp)
            if not is_person:  # 정지 클러터의 다중경로는 평균 제거로 사라지므로 생략
                continue
            # 1회 반사 다중경로: 송신 쪽 또는 수신 쪽 다리가 옆벽/뒷벽에서 반사
            for mp in _mirrors(pts, sp["W"], sp["yb"]):
                Ltm, Atm = _leg(tx, tilts[i], mp, sp, radar.beam)
                Lrm, Arm = _leg(rx, tilts[j], mp, sp, radar.beam)
                add(Ltm + Lr, sp["rho"] * a * Atm * Ar * asp * 0.7)
                add(Lt + Lrm, sp["rho"] * a * At * Arm * asp * 0.7)

        # 벽 앞면 반사 (강한 정지 클러터): 수신 노드를 벽면에 거울상으로 옮겨 계산
        rx_img = np.array([rx[0], 2 * sp["wall_y"] - rx[1]])
        Lw = np.linalg.norm(rx_img - tx)
        mid = (tx + rx_img) / 2
        gw = _gain(tx, tilts[i], mid, radar.beam) * _gain(rx, tilts[j], mid, radar.beam)
        add(np.full(M, Lw), np.full(M, 0.5 * gw / Lw ** 2 * 4))
        # 직접 결합(TX->RX 누설), 단일상태는 매우 강함
        Ld = max(np.linalg.norm(tx - rx), 0.05)
        add(np.full(M, Ld), np.full(M, 0.02 / Ld))
        # 프레임별 공통 위상 잡음 + 열잡음 (IF 영역 백색잡음을 같은 창으로 FFT)
        rp = acc[:, PAD:PAD + N // 2] * np.exp(1j * rng.normal(0, 0.003, M)).astype(np.complex64)[:, None]
        noise = noise_sigma * (rng.normal(size=(M, N)) + 1j * rng.normal(size=(M, N)))
        rp = rp + np.fft.fft(noise * _hann_periodic(N), axis=1)[:, : N // 2]
        out.append(rp.T)
    return np.stack(out)  # [P, R, M]


def people_iter(scene_p):
    return scene_p["people"]


# -------------------------------------------------------------- 특징 ----

def range_bins(radar: RadarConfig):
    r = np.arange(radar.n_samples // 2) * radar.dr
    sel = (r >= radar.range_crop[0]) & (r < radar.range_crop[1])
    return np.where(sel)[0], r[sel]


def features(rp, radar: RadarConfig):
    """[P,R,M] 복소 거리 프로파일 -> [P, R', F] 호흡 대역 로그 전력.

    1) 거리빈별 시간 평균 제거(정지 클러터·벽 반사 제거)
    2) 느린 시간 축 FFT로 0.1~0.8 Hz 호흡 대역만 남김
    """
    idx, _ = range_bins(radar)
    x = rp[:, idx, :]
    x = x - x.mean(axis=-1, keepdims=True)
    M = x.shape[-1]
    X = np.fft.fft(x * np.hanning(M), axis=-1)
    f = np.fft.fftfreq(M, 1 / radar.frame_rate)
    fsel = (f >= radar.breath_band[0]) & (f <= radar.breath_band[1])
    P = np.abs(X[..., fsel]) ** 2
    return P.astype(np.float32)


def generate_one(seed, radar: RadarConfig, scene: SceneConfig):
    rng = np.random.default_rng(seed)
    sp = sample_scene(rng, scene)
    rp = simulate(sp, radar, rng)
    pos = np.full((3, 2), np.nan, dtype=np.float32)
    for k, p in enumerate(sp["people"]):
        pos[k] = p["pos"]
    return features(rp, radar), sp["label"], pos, sp["eps"], sp["t"], sp["snr_db"]
