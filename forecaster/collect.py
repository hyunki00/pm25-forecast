"""공공 API 호출 (에어코리아 · 기상청). 서비스키는 .env / GitHub Secrets에서만 읽는다.

※ 서비스키 승인 후, 아래 주소 · 응답 필드 이름이 활용 신청한 API 문서와 같은지 꼭 확인하세요.
"""
import os
from datetime import datetime, timedelta

import httpx
from dotenv import load_dotenv

from .config import DISTRICTS, KMA_GRID

load_dotenv()
AIRKOREA_KEY = os.getenv("AIRKOREA_SERVICE_KEY", "")
KMA_KEY = os.getenv("KMA_SERVICE_KEY", "")

AIRKOREA = "https://apis.data.go.kr/B552584/ArpltnInforInqireSvc"
KMA_NCST = "https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getUltraSrtNcst"


def _get(url, params, tries=3):
    """재시도 3번 (기획서 리스크 대응)."""
    last = None
    for _ in range(tries):
        try:
            r = httpx.get(url, params=params, timeout=20)
            r.raise_for_status()
            return r.json()
        except Exception as e:  # 네트워크 · 형식 오류
            last = e
    raise RuntimeError(f"API 호출 실패: {url} ({last})")


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None  # "-" 같은 점검 · 결측 표시


def fetch_seoul_air():
    """서울 전체 측정소 실시간 값을 한 번에 받아, 25개 구 도시대기 측정소만 남긴다."""
    data = _get(f"{AIRKOREA}/getCtprvnRltmMesureDnsty", {
        "serviceKey": AIRKOREA_KEY, "returnType": "json", "sidoName": "서울",
        "numOfRows": 100, "pageNo": 1, "ver": "1.0",
    })
    rows = []
    for it in data["response"]["body"]["items"]:
        if it.get("stationName") not in DISTRICTS:
            continue
        rows.append({
            "district": it["stationName"],
            "observed_at": datetime.strptime(it["dataTime"].replace("24:00", "00:00"), "%Y-%m-%d %H:%M")
            + (timedelta(days=1) if it["dataTime"].endswith("24:00") else timedelta()),
            "pm25": _num(it.get("pm25Value")),
            "pm10": _num(it.get("pm10Value")),
            "status": "정상" if it.get("pm25Flag") in (None, "") else it.get("pm25Flag"),
        })
    return rows


def fetch_seoul_weather(now: datetime):
    """기상청 초단기실황 (서울 격자 1곳). 기온 · 습도 · 풍속 · 풍향 · 1시간 강수량."""
    base = now - timedelta(minutes=40)  # 매시 40분 이후에 직전 정시 자료가 올라옴
    data = _get(KMA_NCST, {
        "serviceKey": KMA_KEY, "dataType": "JSON", "numOfRows": 20, "pageNo": 1,
        "base_date": base.strftime("%Y%m%d"), "base_time": base.strftime("%H00"),
        "nx": KMA_GRID[0], "ny": KMA_GRID[1],
    })
    v = {it["category"]: _num(it["obsrValue"]) for it in data["response"]["body"]["items"]["item"]}
    return {"temp": v.get("T1H"), "humidity": v.get("REH"), "wind_speed": v.get("WSD"),
            "wind_dir": v.get("VEC"), "rain": v.get("RN1")}


def fetch_official_forecast(day: datetime):
    """에어코리아 대기질 예보 통보 (서울 PM2.5 하루 등급). 과거 며칠치를 주는지 시작 당일 확인."""
    data = _get(f"{AIRKOREA}/getMinuDustFrcstDspth", {
        "serviceKey": AIRKOREA_KEY, "returnType": "json", "numOfRows": 100, "pageNo": 1,
        "searchDate": day.strftime("%Y-%m-%d"), "InformCode": "PM25",
    })
    return data["response"]["body"]["items"]  # informGrade 안의 "서울 : 보통" 부분을 jobs에서 꺼냄
