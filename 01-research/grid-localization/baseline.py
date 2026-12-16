"""기하 기반 비교 기법: 호흡 에너지 역투영(back-projection).

칸 중심 c마다 경로 (i,j)의 기대 거리 (|tx_i-c| + |c-rx_j| + 벽 초과길이)/2를 계산하고,
그 거리 빈의 호흡 대역 에너지를 9개 경로에서 더해 칸 점수로 쓴다.
경로마다 그 칸에 대한 양방향 빔 이득으로 가중한다.
벽 유전율·두께는 모르는 값이므로 공칭값(eps 5.5, 0.2 m)을 쓴다.
"""
import numpy as np

from radar_sim import RadarConfig, SceneConfig, _gain, _wall_excess, range_bins


def projection_matrix(radar: RadarConfig, scene: SceneConfig, eps=5.5, t=0.2):
    """[칸, 경로, 거리빈] 가중치. 기대 거리 주변을 거리 분해능 폭의 가우시안으로 퍼뜨린다."""
    centers = scene.cell_centers()
    nodes = np.column_stack([radar.node_x, np.full(len(radar.node_x), radar.node_y)])
    _, r = range_bins(radar)
    W = np.zeros((len(centers), len(radar.paths), len(r)), dtype=np.float32)
    for c_i, c in enumerate(centers):
        for p_i, (i, j) in enumerate(radar.paths):
            ex_t, _ = _wall_excess(nodes[i], c, scene.wall_y, t, eps)
            ex_r, _ = _wall_excess(nodes[j], c, scene.wall_y, t, eps)
            half = (np.linalg.norm(c - nodes[i]) + ex_t + np.linalg.norm(c - nodes[j]) + ex_r) / 2
            # 칸 크기(지터 ±0.35 m)만큼 거리 퍼짐을 허용
            w = np.exp(-0.5 * ((r - half) / 0.3) ** 2)
            # 빔폭 15도 고정 빔: 그 칸을 빔 안에 둔 경로일수록 크게 반영 (양방향 전력 이득)
            g = (_gain(nodes[i], radar.node_tilt_deg[i], c, radar.beam)
                 * _gain(nodes[j], radar.node_tilt_deg[j], c, radar.beam)) ** 2
            W[c_i, p_i] = g * w / w.sum()
    return W / W.sum(axis=(1, 2), keepdims=True)


def backprojection_scores(feat, W):
    """feat [B,P,R,F] (선형 전력) -> 칸 점수 [B,칸]."""
    e = feat.sum(-1)                                   # 호흡 대역 합 [B,P,R]
    # 경로별 잡음 바닥(중앙값)으로 나눠 SNR 단위로 바꾸고, 잡음 수준(1)을 뺀다
    e = np.clip(e / (np.median(e, axis=-1, keepdims=True) + 1e-12) - 1.0, 0, None)
    return np.einsum("bpr,cpr->bc", e, W)


def predict_topk(scores, k):
    """사람 수 k를 안다고 가정(oracle)하고 점수 상위 k칸을 고른다."""
    pred = np.zeros_like(scores)
    for b, kk in enumerate(k):
        if kk > 0:
            pred[b, np.argsort(-scores[b])[: int(kk)]] = 1
    return pred
