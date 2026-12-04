"""서울 25개 구 경계(GeoJSON) → 웹 지도용 SVG 경로 파일 (frontend/src/data/seoulMap.js).

한 번만 실행하면 된다. 결과 파일만 프론트엔드가 쓰고, 이 스크립트는 기록용.

실행:  pip install shapely
       python tools/make_seoul_map.py <seoul_municipalities_geo_simple.json 경로>

경계 데이터: 서울 열린데이터광장 '서울시 행정구역 시군구 정보'(2015)를 GeoJSON으로 정리한
https://github.com/southkorea/seoul-maps (juso/2015/json/seoul_municipalities_geo_simple.json)
"""
import json
import math
import sys
from pathlib import Path

from shapely.geometry import shape
from shapely.ops import polylabel, unary_union

WIDTH = 800        # SVG 가로 크기 (세로는 비율대로)
PAD = 24           # 가장자리 여백
SIMPLIFY = 0.00012 # 경계를 살짝 단순화 (파일 크기 줄이기, 모양은 그대로)

src = Path(sys.argv[1])
feats = json.loads(src.read_text(encoding="utf-8"))["features"]
geoms = {f["properties"]["SIG_KOR_NM"]: shape(f["geometry"]).simplify(SIMPLIFY) for f in feats}

# 위경도 → 화면 좌표. 서울 위도(37.5°)에서 경도 1°가 위도 1°보다 짧으니 cos(위도)를 곱해 찌그러짐을 막는다
minx, miny, maxx, maxy = unary_union(list(geoms.values())).bounds
k = math.cos(math.radians((miny + maxy) / 2))
scale = (WIDTH - 2 * PAD) / ((maxx - minx) * k)
height = round((maxy - miny) * scale + 2 * PAD)


def xy(lon, lat):
    return round((lon - minx) * k * scale + PAD, 1), round((maxy - lat) * scale + PAD, 1)


def to_path(geom):
    polys = geom.geoms if geom.geom_type == "MultiPolygon" else [geom]
    parts = []
    for p in polys:
        pts = [xy(*c) for c in p.exterior.coords]
        parts.append("M" + "L".join(f"{x},{y}" for x, y in pts) + "Z")
    return "".join(parts)


districts = []
for name, g in sorted(geoms.items()):
    biggest = max(g.geoms, key=lambda p: p.area) if g.geom_type == "MultiPolygon" else g
    lx, ly = xy(*polylabel(biggest, tolerance=0.0005).coords[0])   # 구 안쪽에서 글자 넣기 좋은 지점
    districts.append({"name": name, "d": to_path(g), "label": [lx, ly]})

outline = to_path(unary_union(list(geoms.values())).buffer(0))   # 서울 전체 외곽 (그림자용)
out = Path(__file__).resolve().parent.parent / "frontend/src/data/seoulMap.js"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(
    "// 자동 생성: tools/make_seoul_map.py (서울 열린데이터광장 행정구역 2015, southkorea/seoul-maps)\n"
    f"export const VIEWBOX = [0, 0, {WIDTH}, {height}];\n"
    f"export const OUTLINE = {json.dumps(outline)};\n"
    f"export const DISTRICT_SHAPES = {json.dumps(districts, ensure_ascii=False)};\n",
    encoding="utf-8")
print(f"저장: {out}  ({out.stat().st_size / 1024:.0f} KB, {len(districts)}개 구, {WIDTH}×{height})")
