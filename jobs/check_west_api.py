"""E6 확인용: 서쪽 측정소 값을 실시간 API(측정소별 실시간 측정정보)로도 받을 수 있는지 확인.

실행:  python -m jobs.check_west_api
학습에 넣은 측정소는 서비스할 때도 매시간 받을 수 있어야 한다. 값이 안 오는 측정소는 E6에서 뺀다.
"""
from forecaster import collect
from jobs.prepare_air import WEST


def main():
    for station in WEST:
        try:
            rows = collect.fetch_station_day(station)
        except Exception as e:
            print(f"{station}: ❌ 실패 ({e})")
            continue
        ok = [r for r in rows if r["pm25"] is not None]
        if not ok:
            print(f"{station}: ❌ 응답은 왔지만 PM2.5 값이 없음 ({len(rows)}줄)")
            continue
        last = max(ok, key=lambda r: r["observed_at"])
        print(f"{station}: ✅ 최근 24시간 중 {len(ok)}시간 값 있음 · 마지막 {last['observed_at']:%m-%d %H시} PM2.5 {last['pm25']}")


if __name__ == "__main__":
    main()
