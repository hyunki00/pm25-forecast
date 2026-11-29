"""에어코리아 최종확정 측정자료(연도별 zip · 월별 xlsx, 전국 · 1년 약 400MB)에서
서울 25개 구 도시대기 PM2.5 · PM10만 뽑아 작은 파일 하나로 만든다.

실행:  python -m jobs.prepare_air
입력:  data/raw/air/ 안의 2018.zip ~ 2026.zip (압축 안 푼 xlsx · csv를 넣어도 됨)
출력:  data/raw/air_seoul.csv.gz  (약 190만 줄, 수십 MB) → 구글 드라이브 pm25/raw/에 올려 Colab에서 사용
"""
import io
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from python_calamine import CalamineWorkbook

from forecaster.config import DISTRICTS

SRC = Path("data/raw/air")
OUT = Path("data/raw/air_seoul.csv.gz")

# 연도마다 열 이름이 조금 다를 수 있어서 후보를 여러 개 둔다
NAME = {"지역": "region", "측정소명": "district", "측정일시": "time",
        "PM25": "pm25", "PM2.5": "pm25", "PM10": "pm10"}


def read_sheet(data: bytes, name: str) -> pd.DataFrame:
    """xlsx · xls · csv 한 개 → 서울 25개 구만 남긴 표."""
    if name.lower().endswith((".xlsx", ".xls")):
        rows = CalamineWorkbook.from_filelike(io.BytesIO(data)).get_sheet_by_index(0).to_python()
        df = pd.DataFrame(rows[1:], columns=[str(c).strip() for c in rows[0]])
    else:
        df = pd.read_csv(io.BytesIO(data), encoding="cp949")
        df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns=NAME)
    missing = {"region", "district", "time", "pm25", "pm10"} - set(df.columns)
    if missing:
        raise ValueError(f"{name}: 열을 못 찾음 {missing} (실제 열: {list(df.columns)})")
    # 서울 + 구 이름 측정소(도시대기)만. 도로변 측정소는 이름이 '강남대로'처럼 달라서 자동으로 빠짐
    df = df[df["region"].astype(str).str.startswith("서울") & df["district"].isin(DISTRICTS)]
    df = df[["district", "time", "pm25", "pm10"]].copy()
    for c in ("pm25", "pm10"):
        df[c] = pd.to_numeric(df[c], errors="coerce")  # 빈칸 '' → NaN
        df.loc[df[c] < 0, c] = np.nan                   # 음수(점검 표시) → NaN
    # 측정일시 2025010124 → 2025-01-02 00:00 (24시는 다음 날 0시)
    s = df["time"].astype("int64").astype(str)
    df["observed_at"] = pd.to_datetime(s.str[:8], format="%Y%m%d") + pd.to_timedelta(s.str[8:10].astype(int), unit="h")
    return df.drop(columns="time")


def iter_files():
    for p in sorted(SRC.iterdir()):
        if p.suffix.lower() == ".zip":
            with zipfile.ZipFile(p) as z:
                for n in sorted(z.namelist()):
                    if n.lower().endswith((".xlsx", ".xls", ".csv")):
                        yield f"{p.name}/{n}", z.read(n)
        elif p.suffix.lower() in (".xlsx", ".xls", ".csv"):
            yield p.name, p.read_bytes()


def main():
    parts = []
    for label, data in iter_files():
        df = read_sheet(data, label)
        parts.append(df)
        print(f"{label}: 서울 {df['district'].nunique()}개 구, {len(df):,}줄")
    air = (pd.concat(parts, ignore_index=True)
           .drop_duplicates(["district", "observed_at"])
           .sort_values(["district", "observed_at"]))
    air.to_csv(OUT, index=False, compression="gzip")
    print(f"\n저장: {OUT}  {len(air):,}줄  {air.observed_at.min()} ~ {air.observed_at.max()}")
    print(air.groupby(air.observed_at.dt.year)["pm25"].agg(["count", "mean"]).round(1))


if __name__ == "__main__":
    main()
