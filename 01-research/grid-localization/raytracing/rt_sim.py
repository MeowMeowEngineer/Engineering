"""레이트레이싱 경로 목록(rt_table.py)으로 9경로 호흡 RDM을 합성한다.

해석 모델(radar_sim.py)과 같은 출력 형식이라 train.py / figures.py를 그대로 쓴다.

표본 하나의 합성 절차
1. 0~3명을 서로 다른 칸에 놓는다. 사람마다 그 칸에서 추적한 위치·회전 하나를 무작위로 고르고,
   상자의 로컬 +y 면과 -y 면 중 어느 쪽이 가슴인지도 무작위로 정한다.
2. 링크 (TX i, RX j)마다, 조각마다, (노드 i -> 조각 경로) x (조각 -> 노드 j 경로) 조합의 반사를 더한다.
     진폭 = a_i * a_j * sqrt(4 pi sigma) / lambda,  sigma = 4 rho A cos(theta_i) cos(theta_s)  (램버트 산란)
     빔 이득 = G_i(노드 i 출발 각도) * G_j(노드 j 출발 각도)   (15도 가우시안 주엽 + 부엽 바닥)
     경로 길이 = c (tau_i + tau_j) - b(t) mv (cos_i + cos_s) - w(t) . (u_i + u_s)
   b(t): 호흡 변위, mv: 조각 면별 움직임 비율(가슴 1, 등 0.3, 옆 0.1, 위 0.05), w(t): 몸 흔들림,
   u: 조각에서 본 경로 도착 방향 단위벡터.
3. 빈 교실의 노드 간 경로(정지)와 열잡음을 더하고 radar_sim.features로 특징을 뽑는다.

한계: 사람끼리 가리거나 사람 사이를 오가는 경로, 몸 자신에 의한 가림(법선 반대쪽 조각은 제외함)
이외의 몸 내부 가림은 없다. 조각 반사는 램버트 산란만 넣었다(정반사 섬광 없음).
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
from radar_sim import C, RadarConfig, _hann_periodic, _hann_tone, features  # noqa: E402

MV = {"chest": 1.0, "back": 0.3, "side": 0.1, "top": 0.05}
RHO = 0.5          # 피부 램버트 반사율 (가정)
PRUNE_DB = 30.0    # 링크마다 가장 강한 조합보다 30 dB 이상 약한 조합은 버림
MAX_PAIRS = 300


class RTTable:
    def __init__(self, path, split=None, test_frac=0.2):
        """split: None(전체), "train"(칸마다 80%), "test"(나머지 20%). 시험 표본이 학습에 쓴
        레이트레이싱 위치·회전을 다시 쓰지 않게 한다."""
        z = np.load(path)
        self.runs = z["runs"]                               # [n, 4] = x, y, cell, rot
        self.pn, self.parea, self.pface = z["patch_n"], z["patch_area"], z["patch_face"]
        self.d = {k: z[k] for k in ("tau", "a", "th_t", "ph_t", "th_r", "ph_r", "valid")}
        self.env = {k[4:]: z[k] for k in z.files if k.startswith("env_")}
        self.n_cells = int(self.runs[:, 2].max()) + 1
        self.by_cell = []
        for c in range(self.n_cells):
            idx = np.where(self.runs[:, 2] == c)[0]
            if split is not None:
                perm = np.random.default_rng(1000 + c).permutation(idx)
                n_test = int(round(len(idx) * test_frac))
                idx = np.sort(perm[:n_test] if split == "test" else perm[n_test:])
            self.by_cell.append(idx)


def _unit(theta, phi):
    return np.stack([np.sin(theta) * np.cos(phi), np.sin(theta) * np.sin(phi), np.cos(theta)], -1)


def beam_amp(theta, phi, node_i, radar, rx=False):
    """Sionna 각도(천정각, x축 기준 방위각) -> 노드 빔 진폭 이득. node_i는 스칼라 또는 배열.
    rx=True이고 radar.rx_hpbw_deg가 있으면 수신 안테나(배열 소자) 빔폭을 쓴다."""
    k = _unit(theta, phi)
    tilt = np.asarray(radar.node_tilt_deg)[node_i]
    az = np.degrees(np.arctan2(k[..., 0], k[..., 1])) - tilt
    el = np.degrees(np.arcsin(np.clip(k[..., 2], -1, 1)))
    hpbw, sl = radar.beam
    if rx and radar.rx_hpbw_deg:
        hpbw = radar.rx_hpbw_deg
    power = np.exp(-4 * np.log(2) * (az ** 2 + el ** 2) / hpbw ** 2)
    g0 = 15.0 / hpbw if radar.beam_gain_loss else 1.0
    return g0 * np.sqrt(np.maximum(power, 10 ** (sl / 10)))


def person_pairs(T, r, radar, chest_plus_y):
    """사람 한 명(경로 목록의 위치 r)의 링크별 반사 조합 목록."""
    lam = C / radar.fc
    rot = np.deg2rad(T.runs[r, 3])
    R = np.array([[np.cos(rot), -np.sin(rot), 0], [np.sin(rot), np.cos(rot), 0], [0, 0, 1]])
    nw = T.pn @ R.T                                                     # [patch, 3]
    d = {k: v[r] for k, v in T.d.items()}                               # [patch, node, P]
    u = _unit(d["th_r"], d["ph_r"])                                     # [patch, node, P, 3]
    cos = np.einsum("kc,knpc->knp", nw, u)
    ok = d["valid"] & (cos > 0)
    nodes = np.arange(d["a"].shape[1])[None, :, None]
    Gt = beam_amp(d["th_t"], d["ph_t"], nodes, radar)
    Gr = beam_amp(d["th_t"], d["ph_t"], nodes, radar, rx=True)
    kx = _unit(d["th_t"], d["ph_t"])[..., 0]                            # 노드에서 본 조각 방향의 x 성분
    face = T.pface
    chest = 0 if chest_plus_y else 1
    mv = np.where(face == chest, MV["chest"], np.where(face == 1 - chest, MV["back"],
                  np.where(face == 2, MV["side"], MV["top"])))
    amp_scale = np.sqrt(4 * np.pi * 4 * RHO * T.parea) / lam            # [patch]
    out = {}
    for (i, j) in radar.paths:
        ai, aj = d["a"][:, i], d["a"][:, j]                             # [patch, P]
        A = (ai[:, :, None] * aj[:, None, :] * amp_scale[:, None, None]
             * np.sqrt(np.clip(cos[:, i, :, None] * cos[:, j, None, :], 0, None))
             * Gt[:, i, :, None] * Gr[:, j, None, :])
        A = A * (ok[:, i, :, None] & ok[:, j, None, :])
        mag = np.abs(A).ravel()
        if mag.max() == 0:
            out[(i, j)] = None
            continue
        keep = np.where(mag >= mag.max() * 10 ** (-PRUNE_DB / 20))[0]
        keep = keep[np.argsort(-mag[keep])][:MAX_PAIRS]
        kk, pi, pj = np.unravel_index(keep, A.shape)
        out[(i, j)] = dict(
            A=A.ravel()[keep],
            L0=C * (d["tau"][kk, i, pi].astype(np.float64) + d["tau"][kk, j, pj]),
            br=-mv[kk] * (cos[kk, i, pi] + cos[kk, j, pj]),
            sw=-(u[kk, i, pi, :2] + u[kk, j, pj, :2]),
            kx=kx[kk, j, pj],
        )
    return out


def sample_people(rng, T, person_probs=(0.1, 0.4, 0.3, 0.2), min_dist=0.45):
    k = rng.choice(len(person_probs), p=person_probs)
    for _ in range(50):
        cells = rng.choice(T.n_cells, size=k, replace=False)
        runs = [int(rng.choice(T.by_cell[c])) for c in cells]
        pos = T.runs[runs, :2]
        if k < 2 or min(np.linalg.norm(pos[a] - pos[b]) for a in range(k) for b in range(a + 1, k)) > min_dist:
            break
    return cells, runs


def _range_kernel(L0, A, radar, PAD, NB):
    """경로마다 거리 FFT 응답 [P, NB]. 호흡·흔들림 변위(수 mm)는 거리 빈(30 cm)보다 훨씬 작아
    거리 응답은 고정 길이 L0로 한 번만 계산하고, 프레임별로는 위상만 바꾼다."""
    N = radar.n_samples
    k0 = (L0 / 2) / radar.dr
    m = np.rint(k0).astype(int)[:, None] + np.arange(-PAD, PAD + 1)
    K = A[:, None] * _hann_tone(k0[:, None] - m, N)
    full = np.zeros((len(L0), NB), np.complex128)
    np.put_along_axis(full, np.clip(m, -PAD, N - 1 + PAD) + PAD, K, axis=1)
    return full


_ENV_CACHE = {}


def steering(kx, radar):
    """수신 배열 소자별 위상 [P, 소자]. 소자는 노드 중심 기준 x축으로 rx_el_spacing 파장 간격.
    소자 위치 d만큼 조각 쪽으로 가까우면 경로가 d*kx만큼 짧다(신호는 exp(+j 2 pi L / lambda) 규약)."""
    n = radar.n_rx_el
    d = (np.arange(n) - (n - 1) / 2) * radar.rx_el_spacing          # 파장 단위
    return np.exp(-1j * 2 * np.pi * np.outer(kx, d))


def env_profiles(T, radar, PAD, NB):
    """빈 교실 노드 간 경로의 거리 응답 (정지, 링크별 [NB]). 빔 설정별로 한 번만 계산."""
    key = (id(T), radar.beam, tuple(radar.node_tilt_deg), radar.n_rx_el, radar.rx_hpbw_deg, radar.rx_el_spacing)
    if key not in _ENV_CACHE:
        lam = C / radar.fc
        E = T.env
        g = beam_amp(E["th_t"], E["ph_t"], E["tx"], radar) * beam_amp(E["th_r"], E["ph_r"], E["rx"], radar, rx=True)
        kx = _unit(E["th_r"], E["ph_r"])[..., 0]
        prof = {}
        for pth in radar.paths:
            m = (E["tx"] == pth[0]) & (E["rx"] == pth[1])
            L0 = C * E["tau"][m]
            A = np.conj(E["a"][m]) * g[m] * np.exp(1j * 2 * np.pi * L0 / lam)
            K = _range_kernel(L0, A, radar, PAD, NB)                              # [P, NB]
            prof[pth] = (steering(kx[m], radar).T @ K)                             # [소자, NB]
        _ENV_CACHE[key] = prof
    return _ENV_CACHE[key]


def simulate_rt(rng, T, radar: RadarConfig, snr_db, people=None):
    N, M = radar.n_samples, radar.n_frames
    lam = C / radar.fc
    t_slow = np.arange(M) / radar.frame_rate
    PAD = 5
    NB = N + 2 * PAD + 1
    env = env_profiles(T, radar, PAD, NB)
    NE = radar.n_rx_el
    acc = {pth: np.repeat(env[pth].reshape(1, -1), M, 0) for pth in radar.paths}   # [M, 소자*NB]

    cells, runs = people if people is not None else sample_people(rng, T)
    labels = np.zeros(T.n_cells, np.float32)
    pos = np.full((3, 2), np.nan, np.float32)
    for n, (c, r) in enumerate(zip(cells, runs)):
        labels[c] = 1
        pos[n] = T.runs[r, :2]
        pairs = person_pairs(T, r, radar, chest_plus_y=rng.random() < 0.5)
        f_br, a_br = rng.uniform(0.18, 0.45), rng.uniform(2e-3, 6e-3)
        ph0, irr = rng.uniform(0, 2 * np.pi), rng.uniform(0, 0.3)
        b = a_br * (np.sin(2 * np.pi * f_br * t_slow + ph0) + irr * np.sin(4 * np.pi * f_br * t_slow + 2 * ph0))
        sway = np.cumsum(rng.normal(0, 1, (M, 2)), axis=0)
        sway = (sway - sway.mean(0)) / (np.abs(sway).max() + 1e-9) * rng.uniform(0.3e-3, 1.5e-3)
        for pth, pr in pairs.items():
            if pr is None:
                continue
            K = _range_kernel(pr["L0"], np.conj(pr["A"]), radar, PAD, NB)              # [P, NB]
            K = (steering(pr["kx"], radar)[:, :, None] * K[:, None, :]).reshape(len(K), NE * NB)
            L = pr["L0"][:, None] + pr["br"][:, None] * b[None] + pr["sw"] @ sway.T    # [P, M]
            acc[pth] += np.exp(1j * 2 * np.pi * L / lam).T @ K

    a_ref = lam / ((4 * np.pi) ** 1.5 * 3.0 ** 2)   # 3 m, 1 m^2, 이득 1 표적 (해석 모델과 같은 SNR 기준)
    sigma = a_ref / np.sqrt(2) * 10 ** (-snr_db / 20)
    out = []
    for pth in radar.paths:
        jit = np.exp(1j * rng.normal(0, radar.phase_jitter_rad, M))[:, None]
        els = []
        for e in range(NE):
            rp = acc[pth][:, e * NB + PAD:e * NB + PAD + N // 2] * jit
            noise = sigma * (rng.normal(size=(M, N)) + 1j * rng.normal(size=(M, N)))
            rp = rp + np.fft.fft(noise * _hann_periodic(N), axis=1)[:, : N // 2]
            els.append(rp.T.astype(np.complex64))
        out.append(els[0] if NE == 1 else np.stack(els))
    return np.stack(out), labels, pos   # [P, R, M] 또는 [P, 소자, R, M]


_TABLE = None


def init_worker(path, split=None):
    global _TABLE
    _TABLE = RTTable(path, split)


def table_node_x(path):
    """경로 목록에 저장된 노드 x 위치."""
    return tuple(float(x) for x in np.load(path)["node_pos"][:, 0])


def fan_tilts(node_x, tilt):
    """노드 x 위치에 비례하는 부채꼴 기울기. 가장 바깥 노드가 tilt도(양수 = 바깥쪽, 음수 = 안쪽)."""
    xm = max(abs(x) for x in node_x)
    return tuple(float(tilt * x / xm) for x in node_x)


def generate_one_rt(seed, radar=None, snr_range=(10.0, 40.0)):
    radar = radar or RadarConfig()
    rng = np.random.default_rng(seed)
    snr = rng.uniform(*snr_range)
    rp, y, pos = simulate_rt(rng, _TABLE, radar, snr)
    if radar.n_rx_el > 1:
        # 소자 축 FFT로 각도 빔을 만든다 -> 특징 [경로 x 각도, 거리, 호흡 주파수]
        P, NE, R, M = rp.shape
        # 소자 위상이 exp(-j 2 pi d kx)이므로 역FFT를 쓰면 각도 빈 k가 kx = 2 * spacing * k / n_angle에 놓인다
        ang = np.fft.fftshift(np.fft.ifft(rp, n=radar.n_angle, axis=1), axes=1) * radar.n_angle / np.sqrt(NE)
        f = features(ang.reshape(P * radar.n_angle, R, M), radar)
        return f, y, pos, np.nan, np.nan, snr
    return features(rp, radar), y, pos, np.nan, np.nan, snr
