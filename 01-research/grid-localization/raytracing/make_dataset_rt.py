"""레이트레이싱 경로 목록으로 데이터셋을 만든다. 사용법: python make_dataset_rt.py [--frac 1.0]

출력 형식은 ../make_dataset.py와 같다(data_rt/*.npz). train/val은 칸마다 80% 위치, test는 나머지
20% 위치를 쓴다. test_shift는 다른 교실(콘크리트 0.1 m 벽, 금속 사물함, 책상 배치 변경)의 경로 목록을 쓴다.
"""
import os

# 프로세스마다 BLAS 스레드를 1개로 제한한다. 4개 프로세스가 각자 여러 스레드를 띄우면
# 복소 행렬곱이 서로 경합해 수 배 느려졌다.
for _v in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_v, "1")

import argparse
import sys
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rt_sim  # noqa: E402

SPLITS = {  # 이름: (시드 시작, 개수, 경로 목록, 위치 분할)
    "train": (0, 24000, "table_base.npz", "train"),
    "val": (1_000_000, 3000, "table_base.npz", "train"),
    "test": (2_000_000, 4000, "table_base.npz", "test"),
    "test_shift": (3_000_000, 4000, "table_shift.npz", None),
}

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--frac", type=float, default=1.0)
    ap.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "data_rt"))
    ap.add_argument("--splits", nargs="+", default=list(SPLITS))
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    for name in a.splits:
        s0, n, table, split = SPLITS[name]
        n = int(n * a.frac)
        with Pool(4, initializer=rt_sim.init_worker, initargs=(os.path.join(HERE, table), split)) as pool:
            res = []
            for k, r in enumerate(pool.imap(rt_sim.generate_one_rt, range(s0, s0 + n), chunksize=32)):
                res.append(r)
                if (k + 1) % 2000 == 0:
                    print(f"  {name} {k + 1}/{n}", flush=True)
        X, Y, P, E, T, S = map(np.stack, zip(*res))
        np.savez_compressed(os.path.join(a.out, f"{name}.npz"), X=X, Y=Y, pos=P, eps=E, t=T, snr=S)
        print(f"{name}: X{X.shape} 평균 인원 {Y.sum(1).mean():.2f}", flush=True)
