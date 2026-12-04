"""공공 API 호출 (에어코리아 · 기상청). 서비스키는 .env / GitHub Secrets에서만 읽는다.

※ 서비스키 승인 후, 아래 주소 · 응답 필드 이름이 활용 신청한 API 문서와 같은지 꼭 확인하세요.
"""
import os
from datetime import datetime, timedelta

import httpx
from dotenv import load_dotenv

from .config import DISTRICTS, KMA_ASOS_STATION, KMA_GRID

load_dotenv()
AIRKOREA_KEY = os.getenv("AIRKOREA_SERVICE_KEY", "")
KMA_KEY = os.getenv("KMA_SERVICE_KEY", "")

AIRKOREA = "https://apis.data.go.kr/B552584/ArpltnInforInqireSvc"
KMA_NCST = "https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getUltraSrtNcst"
KMA_VILAGE = "https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst"   # 단기예보 (E10)
KMA_ASOS = "https://apis.data.go.kr/1360000/AsosHourlyInfoService/getWthrDataList"


def _get(url, params, tries=3):
    """재시도 3번 (기획서 리스크 대응). API가 거절하면 그 이유를 에러로 보여 준다."""
    last = None
    for _ in range(tries):
        try:
            r = httpx.get(url, params=params, timeout=20)
            r.raise_for_status()
            data = r.json()
            break  # 받기 성공 → 재시도 그만
        except Exception as e:  # 네트워크 · 형식 오류
            last = e
    else:
        raise RuntimeError(f"API 호출 실패: {url} ({last})")
    head = data.get("response", {}).get("header", {})
    if head.get("resultCode", "00") != "00":
        raise RuntimeError(f"API 거절 {head.get('resultCode')}: {head.get('resultMsg')} ({url.rsplit('/', 1)[-1]})")
    return data


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None  # "-" 같은 점검 · 결측 표시


def _parse_time(s):
    """에어코리아 시각 '2026-11-30 24:00' → 12월 1일 0시 (24시는 다음 날 0시)."""
    if s.endswith("24:00"):
        return datetime.strptime(s[:10], "%Y-%m-%d") + timedelta(days=1)
    return datetime.strptime(s, "%Y-%m-%d %H:%M")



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
            "observed_at": _parse_time(it["dataTime"]),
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

def fetch_station_day(station, term="DAILY"):
    """측정소 하나의 최근 값. 측정소별 실시간 측정정보 API.

    term: "DAILY" = 최근 24시간 (빈 시간 채우기 · 서쪽 측정소 매시간 수집),
          "MONTH" = 최근 한 달 (서쪽 측정소를 처음 모을 때 72시간을 한 번에 채우기)
    """
    data = _get(f"{AIRKOREA}/getMsrstnAcctoRltmMesureDnsty", {
        "serviceKey": AIRKOREA_KEY, "returnType": "json", "stationName": station,
        "dataTerm": term, "numOfRows": 30 if term == "DAILY" else 800, "pageNo": 1, "ver": "1.0",
    })
    return [{
        "district": station,
        "observed_at": _parse_time(it["dataTime"]),
        "pm25": _num(it.get("pm25Value")),
        "pm10": _num(it.get("pm10Value")),
        "status": "정상" if it.get("pm25Flag") in (None, "") else it.get("pm25Flag"),
    } for it in data["response"]["body"]["items"]]


def fetch_weather_at(hour: datetime):
    """특정 정시의 초단기실황. 아직 안 올라왔거나 너무 오래된 시각이면 None."""
    try:
        data = _get(KMA_NCST, {
            "serviceKey": KMA_KEY, "dataType": "JSON", "numOfRows": 20, "pageNo": 1,
            "base_date": hour.strftime("%Y%m%d"), "base_time": hour.strftime("%H00"),
            "nx": KMA_GRID[0], "ny": KMA_GRID[1],
        })
        items = data["response"]["body"]["items"]["item"]
    except Exception:
        return None
    v = {it["category"]: _num(it["obsrValue"]) for it in items}
    return {"temp": v.get("T1H"), "humidity": v.get("REH"), "wind_speed": v.get("WSD"),
            "wind_dir": v.get("VEC"), "rain": v.get("RN1")}


def _pcp(v):
    """단기예보 강수량 글자 → mm. '강수없음' 0, '1mm 미만' 0.5, '30.0~50.0mm' 40, '50.0mm 이상' 50."""
    v = str(v or "").replace("mm", "").strip()
    if not v or v == "강수없음":
        return 0.0
    if "미만" in v:
        return 0.5
    if "~" in v:
        a, b = v.split("~")
        return (float(a) + float(b)) / 2
    return float(v.replace("이상", "").strip())


def fetch_vilage_fcst(now: datetime):
    """기상청 단기예보 {정시: 날씨} (앞으로 2~3일, 1시간 간격). E10 입력 '앞으로 24시간 날씨'의 재료.

    발표 시각은 하루 8번 (02 · 05 · 08 · 11 · 14 · 17 · 20 · 23시), 발표 후 10분쯤부터 조회 가능 → 15분 여유.
    """
    t = now - timedelta(minutes=15)
    base_hour = max((h for h in (2, 5, 8, 11, 14, 17, 20, 23) if h <= t.hour), default=None)
    base = (t.replace(hour=base_hour) if base_hour is not None
            else (t - timedelta(days=1)).replace(hour=23)).replace(minute=0, second=0, microsecond=0)
    data = _get(KMA_VILAGE, {
        "serviceKey": KMA_KEY, "dataType": "JSON", "numOfRows": 1000, "pageNo": 1,
        "base_date": base.strftime("%Y%m%d"), "base_time": base.strftime("%H00"),
        "nx": KMA_GRID[0], "ny": KMA_GRID[1],
    })
    names = {"TMP": "temp", "REH": "humidity", "WSD": "wind_speed", "VEC": "wind_dir", "PCP": "rain"}
    out = {}
    for it in data["response"]["body"]["items"]["item"]:
        key = names.get(it["category"])
        if key is None:
            continue
        t = datetime.strptime(it["fcstDate"] + it["fcstTime"], "%Y%m%d%H%M")
        out.setdefault(t, {})[key] = _pcp(it["fcstValue"]) if key == "rain" else _num(it["fcstValue"])
    return out


def fetch_asos_range(start: datetime, end: datetime):
    """기상청 ASOS 서울(108) 시간자료 {정시: 날씨}. 어제까지만 조회되므로, 초단기실황으로 못 받는 하루 넘은 빈 시간을 채울 때 쓴다.
    (학습에 쓴 과거 날씨와 같은 관측소라 값의 뜻이 같다)"""
    end = min(end, datetime.now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=1))
    if end < start:
        return {}
    data = _get(KMA_ASOS, {
        "serviceKey": KMA_KEY, "pageNo": 1, "numOfRows": 999, "dataType": "JSON",
        "dataCd": "ASOS", "dateCd": "HR", "stnIds": KMA_ASOS_STATION,
        "startDt": start.strftime("%Y%m%d"), "startHh": start.strftime("%H"),
        "endDt": end.strftime("%Y%m%d"), "endHh": end.strftime("%H"),
    })
    out = {}
    for it in data["response"]["body"]["items"]["item"]:
        out[datetime.strptime(it["tm"], "%Y-%m-%d %H:%M")] = {
            "temp": _num(it.get("ta")), "humidity": _num(it.get("hm")), "wind_speed": _num(it.get("ws")),
            "wind_dir": _num(it.get("wd")), "rain": _num(it.get("rn")) or 0.0}   # 강수 빈칸 = 비 안 옴
    return out


def fetch_official_forecast(day: datetime):
    """에어코리아 대기질 예보 통보 (서울 PM2.5 하루 등급). 과거 며칠치를 주는지 시작 당일 확인."""
    data = _get(f"{AIRKOREA}/getMinuDustFrcstDspth", {
        "serviceKey": AIRKOREA_KEY, "returnType": "json", "numOfRows": 100, "pageNo": 1,
        "searchDate": day.strftime("%Y-%m-%d"), "InformCode": "PM25",
    })
    return data["response"]["body"]["items"]  # informGrade 안의 "서울 : 보통" 부분을 jobs에서 꺼냄
