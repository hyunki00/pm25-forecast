"""프로젝트 전체가 같이 쓰는 고정 값 (노트북 · 배치 · 백엔드 공통)"""

# 서울 25개 구 (에어코리아 도시대기 측정소 이름 = 구 이름)
DISTRICTS = [
    "강남구", "강동구", "강북구", "강서구", "관악구", "광진구", "구로구", "금천구",
    "노원구", "도봉구", "동대문구", "동작구", "마포구", "서대문구", "서초구", "성동구",
    "성북구", "송파구", "양천구", "영등포구", "용산구", "은평구", "종로구", "중구", "중랑구",
]
DISTRICT_ID = {name: i for i, name in enumerate(DISTRICTS)}

# 윈도우: 과거 72시간을 보고 앞으로 24시간을 예측
INPUT_HOURS = 72
HORIZON = 24

# 모델 입력 특징 순서 (학습과 서비스가 반드시 같아야 함 → config.json에도 저장)
FEATURES = [
    "pm25", "pm10",
    "temp", "humidity", "wind_speed", "wind_sin", "wind_cos", "rain",
    "hour_sin", "hour_cos", "dow_sin", "dow_cos", "month_sin", "month_cos",
]
TARGET = "pm25"

# 결측 처리: 이 시간 이하의 빈칸만 앞뒤 값으로 채움
MAX_INTERP_HOURS = 3

# 분할 (연도 기준, 섞지 않음). 2025년 자료가 없으면 한 해씩 당긴다.
SPLIT_YEARS = {"train": (2018, 2023), "val": (2024, 2024), "test": (2025, 2025)}

# PM2.5 등급 (㎍/㎥). 개발 때 환경부 · 에어코리아 현재 기준을 확인해 확정
GRADES = [  # (이 값 이하, 등급)
    (15, "좋음"),
    (35, "보통"),
    (75, "나쁨"),
    (float("inf"), "매우나쁨"),
]

# 기상 관측 지점: 서울 ASOS 108, 단기예보 격자(서울시청 부근) nx=60, ny=127
KMA_ASOS_STATION = 108
KMA_GRID = (60, 127)

SEED = 42
