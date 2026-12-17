# 01 · 연구

아주대학교 RF System Technologies Lab (지도교수 김정욱) 석박통합과정 장은성의 연구 이력입니다.

## 연구 관심 분야

- 렌즈 배열 안테나를 이용한 벽 투과 인체 탐지용 이중편파 분산형 FMCW 레이다
- 벽 투과 인체 탐지를 위한 AI 레이다 신호처리
- 드론 탐지용 광각 스캔 위상배열 안테나 시스템
- 저손실 동축 케이블

## 논문

### 국제 저널
1. **Eunsung Jang**, Jae-Woo Park, Kyung-Hwan Park, Ja-Yol Lee, Hyun-Seok Kim, and Jeong-Wook Kim, "Design of dual-polarized distributed FMCW radar system with high-gain lens array antenna for through-the-wall human detection application," *IEEE Internet of Things Journal*, 2025.
2. (심사 중) **Eunsung Jang**, Eunsung You, and Jeong-Wook Kim\*, "Coaxial Cable Loss Reduction through Uniform Air-Hole PTFE Dielectric Fabricated by Ram Extrusion."

### 국제 학술대회
1. **Eunsung Jang**, Jae-Woo Park, Kyunghwan Park, Hyunseok Kim, Jayol Lee, and Jeong-Wook Kim, "Machine Learning Selection of Range Bins for Coherent Integration in Distributed Radar Observing Frontal and Lateral Motion," *2025 Asia-Pacific Microwave Conference (APMC)*, 2025.

### 국내 학술대회
1. **장은성**, 최승혁, 조민준, 박재우, 김성훈, 김정욱, "C-band ISAC 응용을 위한 이중편파 고이득 렌즈 결합 적층 패치 안테나 단위 셀 설계," 2026년도 한국통신학회 하계종합학술발표회, 2026.
2. **장은성**, 박재우, 박경환, 이자열, 김현석, 김정욱, "분산형 이중 편파 FMCW 레이다에서 대역 에너지 차 기반 채널 결합을 이용한 벽 투과 사람 탐지," 2026년도 한국전자파학회 동계종합학술대회, 2026.
3. **장은성**, 박재우, 김정욱, 박경환, 이자열, 김현석, "벽 투과 인체 탐지를 위한 이중 편파 분산형 FMCW 레이다," 2025년도 한국전자파학회 하계종합학술대회, 2025.

## 수상 및 장학

| 연도 | 내용 |
|---|---|
| 2026 | 석사우수장학(이공계) 장학생 |
| 2026 | BK21 대학원혁신 우수논문상 금상 |
| 2025 | 제24회 전파분야 대학원생 논문공모전 장려상: "고이득 렌즈 배열 안테나를 이용한 이중 편파 분산형 FMCW 레이더 시스템 설계 및 벽 뒤 인체 탐지 응용" (장은성, 박경환, 김정욱) |
| 2024 | Encouragement Award, 2024 Industry-Academia Fair, Department of Electrical and Computer Engineering, Ajou University |

## 연구 주제

| 주제 | 키워드 | 기간 | 결과물 |
|---|---|---|---|
| [벽 투과 인체 탐지 분산형 FMCW 레이다](#벽-투과-인체-탐지-분산형-fmcw-레이다) | 이중편파, 렌즈 배열 안테나, 분산 레이다, AI 신호처리 | | IEEE IoT-J 2025, APMC 2025, KIEES 2025·2026 |
| [광각 이중편파 안테나](#광각-이중편파-안테나) | X밴드, ±80° 스캔, LHCP/RHCP, 드론 탐지 | | 설계·제작·측정·실험 end-to-end |
| [C-band ISAC 렌즈 결합 패치 안테나](#c-band-isac-렌즈-결합-패치-안테나) | 이중편파, 적층 패치, 렌즈 | | KICS 2026 |
| [저손실 동축 케이블](#저손실-동축-케이블) | 공기홀 PTFE, 램 압출 | | 저널 심사 중 |
| [X밴드 아날로그 빔포밍 SAR](#x밴드-아날로그-빔포밍-sar) | ADAR1000, 3TX 3RX, 윌킨슨 분배기 | | |
| [분산 레이다 딥러닝 격자 위치 추정](grid-localization/README.md) | 3T3R 분산 FMCW, 9경로 호흡 RDM, CNN, X밴드 15° 빔, 레이트레이싱 | 2026-12 | 시뮬레이션 타당성 검토, 선행연구 23편 정리 |
| [안테나 설계 자동화·대리 모형](../02-ai-engineering/README.md#안테나-설계-자동화-루프-비공개-연구-저장소) | LLM 연동 EM Simulator 자동화, 블록 조합 예측 | 2026-10 | 비공개 저장소 |

## 벽 투과 인체 탐지 분산형 FMCW 레이다
- **목표**: 벽 뒤에 있는 사람을 탐지하는 이중편파 분산형 FMCW 레이다 시스템
- **내 역할**:
- **방법**: 고이득 렌즈 배열 안테나, 이중편파 채널 결합(대역 에너지 차 기반), 머신러닝 기반 거리 빈 선택과 코히어런트 적분
- **결과**: IEEE Internet of Things Journal (2025), APMC 2025, 한국전자파학회 2025 하계·2026 동계 발표, 전파분야 대학원생 논문공모전 장려상

## 광각 이중편파 안테나
- **목표**: 드론 탐지용 광각 스캔 위상배열 안테나
- **내 역할**: 설계부터 실험까지 전 과정을 혼자 수행 (end-to-end)
- **방법**: EM Simulator 설계 → 실제 제작 → 측정 → 실험용 지그 설계 → RAPA 측정 → 빔포밍 실험
- **결과**: 시제품 제작, RAPA 측정 및 실험 완료 (실험용 아크릴 지그 도면: [02 AI 활용](../02-ai-engineering/README.md#하드웨어-구현-위상배열빔포밍-하드웨어))

## C-band ISAC 렌즈 결합 패치 안테나
- **목표**: C-band 통신·센싱 통합(ISAC)용 이중편파 고이득 안테나 단위 셀
- **내 역할**:
- **방법**: 렌즈 결합 적층 패치 구조
- **결과**: 2026년도 한국통신학회 하계종합학술발표회 발표

## 저손실 동축 케이블
- **목표**: 동축 케이블 손실 저감
- **내 역할**: EM Simulator 기반 시뮬레이션, 디자인 최적화, 논문 작성, 리뷰 대응 (제1저자)
- **방법**: 램 압출로 균일한 공기홀을 낸 PTFE 유전체
- **결과**: 저널 논문 심사 중

## X밴드 아날로그 빔포밍 SAR
- **목표**:
- **내 역할**: ADAR1000 SPI 빔 제어 매뉴얼 작성, 수신단 역전압 디버깅 프로토콜 정리
- **방법**:
- **결과**:

## 분산 레이다 딥러닝 격자 위치 추정
- **목표**: 벽 밖 3T3R 분산 FMCW 레이다(8.3~8.8 GHz, 빔폭 15°)로 7 m × 7 m 교실 안 사람 위치를 1.5 m 격자 칸 단위로 추정
- **방법**: 단일상태 3개·이중상태 6개 경로의 호흡 대역 RDM을 칸의 신호 패턴으로 보고 CNN으로 칸별 점유를 학습. 시뮬레이터, 역투영 비교 기법, 빔폭 비교까지 직접 구현
- **결과**: 빔이 닿는 바깥 열 앞쪽 칸은 1명 위치 60~84% 정답. 15° 고정 부채꼴 빔으로는 안쪽 열이 빔 밖이거나 좌우 대칭이라 교실 전체 추정은 안 됨. 빔이 겹치는 30° 조건에서 이중상태 경로가 안쪽 칸 정답률을 5~19%에서 22~33%로 올림. Sionna RT로 교실을 3차원 모델링한 레이트레이싱에서도 같은 결론을 확인했고, 반사 경로가 많은 실제 구조에서 CNN이 역투영보다 6.2%p 앞섬. 레이트레이싱으로 개선 방법을 비교한 결과, 노드를 4개로 늘려 칸 열마다 1개씩 두면 완전 일치율이 28.8%에서 60.7%로, SNR을 10 dB 더 확보하면 76%까지 오름. 격자를 4.5 m 이하로 줄이면 노드 3개로도 약 40%. 장비 값(TX 2 dBm, 안테나 21 dBi)으로 SNR을 계산하면 기존 배치로도 같은 교실 94.4%이고, 벽·가구가 바뀐 교실에서는 48.4%로 떨어짐. [상세](grid-localization/README.md)
