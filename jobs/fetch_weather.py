"""학습용 날씨: 기상청 ASOS 시간자료 API로 서울(108) 2018~2025년을 받아 연도별 CSV로 저장.

실행:  python -m jobs.fetch_weather              (2018~2025)
       python -m jobs.fetch_weather 2024 2025    (원하는 연도만)
저장:  data/raw/weather/asos_108_2018.csv ...  → 노트북 01이 그대로 읽음 (열 이름 · 인코딩 맞춤)
"""
import calendar
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import httpx
import pandas as pd
from dotenv import load_dotenv

from forecaster.config import KMA_ASOS_STATION

load_dotenv()
KEY = os.getenv("KMA_SERVICE_KEY", "")
URL = "https://apis.data.go.kr/1360000/AsosHourlyInfoService/getWthrDataList"
OUT = Path("data/raw/weather")

# API 응답 필드 → 노트북 01의 WCOLS와 같은 한글 열 이름
FIELDS = {"tm": "일시", "ta": "기온(°C)", "hm": "습도(%)", "ws": "풍속(m/s)",
          "wd": "풍향(16방위)", "rn": "강수량(mm)"}


def fetch_month(year, month):
    """한 달치 시간자료 (최대 744줄 → 한 번에 999줄 요청)."""
    start = date(year, month, 1)
    end = date(year, month, calendar.monthrange(year, month)[1])
    end = min(end, date.today() - timedelta(days=1))  # 어제까지만 조회 가능
    if end < start:
        return []
    params = {"serviceKey": KEY, "pageNo": 1, "numOfRows": 999, "dataType": "JSON",
              "dataCd": "ASOS", "dateCd": "HR", "stnIds": KMA_ASOS_STATION,
              "startDt": start.strftime("%Y%m%d"), "startHh": "00",
              "endDt": end.strftime("%Y%m%d"), "endHh": "23"}
    for _ in range(3):  # 재시도 3번
        try:
            r = httpx.get(URL, params=params, timeout=30)
            r.raise_for_status()
            body = r.json()["response"]
            if body["header"]["resultCode"] != "00":
                raise RuntimeError(body["header"]["resultMsg"])
            items = body["body"]["items"]["item"]
            return [{v: it.get(k) for k, v in FIELDS.items()} for it in items]
        except Exception as e:
            last = e
    raise RuntimeError(f"{year}-{month:02d} 실패: {last}")


def main():
    years = [int(y) for y in sys.argv[1:]] or list(range(2018, 2026))
    OUT.mkdir(parents=True, exist_ok=True)
    for y in years:
        rows = []
        for m in range(1, 13):
            rows += fetch_month(y, m)
            print(f"\r{y}년 {m:2d}월까지 {len(rows):,}줄", end="")
        df = pd.DataFrame(rows, columns=list(FIELDS.values()))
        path = OUT / f"asos_{KMA_ASOS_STATION}_{y}.csv"
        df.to_csv(path, index=False, encoding="cp949")  # 노트북이 cp949로 읽음
        print(f"  → {path}")


if __name__ == "__main__":
    main()
