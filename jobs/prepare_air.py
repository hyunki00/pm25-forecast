"""에어코리아 최종확정 측정자료(연도별 zip · 월별 xlsx, 전국 · 1년 약 400MB)에서
① 서울 25개 구 도시대기 PM2.5 · PM10과 ② 서쪽(인천 · 서해) 측정소 PM2.5 · PM10을 뽑아 작은 파일로 만든다.

실행:  python -m jobs.prepare_air
입력:  data/raw/air/ 안의 2018.zip ~ 2026.zip (압축 안 푼 xlsx · csv를 넣어도 됨)
출력:  data/raw/air_seoul.csv.gz  (서울 25개 구, 약 190만 줄)
       data/raw/air_west.csv.gz   (서쪽 측정소, E6 실험용)
       → 둘 다 구글 드라이브 pm25/raw/에 올려 Colab에서 사용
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
OUT_WEST = Path("data/raw/air_west.csv.gz")

# 연도마다 열 이름이 조금 다를 수 있어서 후보를 여러 개 둔다
NAME = {"지역": "region", "측정소명": "district", "측정일시": "time",
        "PM25": "pm25", "PM2.5": "pm25", "PM10": "pm10", "망": "net"}

# E6 후보: 서울보다 서쪽에서 유입을 먼저 보는 측정소 (이름: 측정망).
# 인천은 2026년에 구 이름이 바뀌어(서구 → 서해구 등) 지역 대신 '인천으로 시작 + 측정소 이름 + 측정망'으로 찾는다.
# 석모리 · 덕적도는 같은 이름으로 교외대기 · 국가배경농도 두 개가 있어 측정망까지 맞춘다.
WEST = {
    "백령도": "국가배경농도",  # 서해 최북단 섬
    "석모리": "국가배경농도",  # 강화도
    "덕적도": "국가배경농도",  # 인천 남서쪽 섬
    "연희": "도시대기",       # 인천 서쪽 도시 (서울 바로 앞)
}


def _clean(df: pd.DataFrame) -> pd.DataFrame:
    """측정값 숫자로, 측정일시 → observed_at."""
    df = df[["district", "time", "pm25", "pm10"]].copy()
    for c in ("pm25", "pm10"):
        df[c] = pd.to_numeric(df[c], errors="coerce")  # 빈칸 '' → NaN
        df.loc[df[c] < 0, c] = np.nan                   # 음수(점검 표시) → NaN
    # 측정일시 2025010124 → 2025-01-02 00:00 (24시는 다음 날 0시)
    s = df["time"].astype("int64").astype(str)
    df["observed_at"] = pd.to_datetime(s.str[:8], format="%Y%m%d") + pd.to_timedelta(s.str[8:10].astype(int), unit="h")
    return df.drop(columns="time")


def read_sheet(data: bytes, name: str):
    """xlsx · xls · csv 한 개 → (서울 25개 구 표, 서쪽 측정소 표)."""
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
    region = df["region"].astype(str)
    # ① 서울 + 구 이름 측정소(도시대기)만. 도로변 측정소는 이름이 '강남대로'처럼 달라서 자동으로 빠짐
    seoul = _clean(df[region.str.startswith("서울") & df["district"].isin(DISTRICTS)])
    # ② 서쪽 측정소
    w = df[region.str.startswith("인천") & df["district"].isin(WEST)]
    if "net" in w.columns:
        w = w[w["net"].astype(str).str.strip() == w["district"].map(WEST)]
    west = _clean(w)
    return seoul, west


def iter_files():
    for p in sorted(SRC.iterdir()):
        if p.suffix.lower() == ".zip":
            with zipfile.ZipFile(p) as z:
                for n in sorted(z.namelist()):
                    if n.lower().endswith((".xlsx", ".xls", ".csv")):
                        yield f"{p.name}/{n}", z.read(n)
        elif p.suffix.lower() in (".xlsx", ".xls", ".csv"):
            yield p.name, p.read_bytes()


def _save(parts, path):
    out = (pd.concat(parts, ignore_index=True)
           .drop_duplicates(["district", "observed_at"])
           .sort_values(["district", "observed_at"]))
    out.to_csv(path, index=False, compression="gzip")
    print(f"\n저장: {path}  {len(out):,}줄  {out.observed_at.min()} ~ {out.observed_at.max()}")
    return out


def main():
    seoul_parts, west_parts = [], []
    for label, data in iter_files():
        seoul, west = read_sheet(data, label)
        seoul_parts.append(seoul)
        west_parts.append(west)
        print(f"{label}: 서울 {seoul['district'].nunique()}개 구 {len(seoul):,}줄 · 서쪽 {sorted(west['district'].unique())}")
    if not seoul_parts:
        raise SystemExit(f"{SRC.resolve()} 폴더에 zip · xlsx · csv 파일이 없어요. 에어코리아에서 받은 2018.zip ~ 2026.zip을 넣어 주세요.")

    air = _save(seoul_parts, OUT)
    print(air.groupby(air.observed_at.dt.year)["pm25"].agg(["count", "mean"]).round(1))

    west = _save(west_parts, OUT_WEST)
    # 측정소마다 연도별로 PM2.5 값이 있는 시간 수 (1년 = 8,760시간). 빈 해가 있으면 E6에 쓰기 어려움
    cover = west.dropna(subset=["pm25"]).groupby([west.observed_at.dt.year, "district"]).size().unstack(fill_value=0)
    print("\n서쪽 측정소 연도별 PM2.5 시간 수")
    print(cover.to_string())


if __name__ == "__main__":
    main()
