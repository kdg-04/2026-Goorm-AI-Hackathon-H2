"""대구시 외곽 경계 생성 스크립트.

data/processed/daegu_dong.geojson (행정동 150개)을 합쳐서
대구시 외곽 경계를 data/processed/daegu_boundary.json에 저장한다.

출력 좌표 순서: [lat, lng] (카카오맵 형식, GeoJSON [lng, lat]과 반대)
점 수를 300~1000개로 단순화한다.
"""

import json
import sys
from pathlib import Path

try:
    from shapely.geometry import shape, mapping
    from shapely.ops import unary_union
except ImportError:
    print("shapely 필요: pip install shapely", file=sys.stderr)
    sys.exit(1)

SCRIPT_DIR = Path(__file__).resolve().parent
DATA_DIR = SCRIPT_DIR.parent / "processed"
INPUT = DATA_DIR / "daegu_dong.geojson"
OUTPUT = DATA_DIR / "daegu_boundary.json"

TARGET_POINTS = 600


def simplify_to_target(geom, target_min=300, target_max=1000):
    """점 수가 target_min~target_max 범위가 되도록 단순화."""
    def count_coords(g):
        m = mapping(g)
        total = 0
        if m["type"] == "Polygon":
            for ring in m["coordinates"]:
                total += len(ring)
        elif m["type"] == "MultiPolygon":
            for poly in m["coordinates"]:
                for ring in poly:
                    total += len(ring)
        return total

    n = count_coords(geom)
    if n <= target_max:
        return geom

    lo, hi = 0.0, 0.01
    for _ in range(30):
        mid = (lo + hi) / 2
        simplified = geom.simplify(mid, preserve_topology=True)
        c = count_coords(simplified)
        if c < target_min:
            hi = mid
        elif c > target_max:
            lo = mid
        else:
            return simplified
        if hi - lo < 1e-8:
            break
    return geom.simplify((lo + hi) / 2, preserve_topology=True)


def extract_boundary(geom):
    """GeoJSON 좌표를 [lat, lng] 순서로 변환하여 반환."""
    m = mapping(geom)
    rings = []
    if m["type"] == "Polygon":
        for ring in m["coordinates"]:
            rings.append([[lat, lng] for lng, lat in ring])
    elif m["type"] == "MultiPolygon":
        for poly in m["coordinates"]:
            for ring in poly:
                rings.append([[lat, lng] for lng, lat in ring])
    return rings


def main():
    with open(INPUT, encoding="utf-8") as f:
        gj = json.load(f)

    geoms = []
    for feat in gj["features"]:
        geoms.append(shape(feat["geometry"]))

    merged = unary_union(geoms)
    simplified = simplify_to_target(merged)
    boundary = extract_boundary(simplified)

    total_points = sum(len(ring) for ring in boundary)
    print(f"입력: {len(gj['features'])}개 행정동")
    print(f"합침 결과: {merged.geom_type}, 단순화 후: {simplified.geom_type}")
    print(f"경계 ring 수: {len(boundary)}, 총 점 수: {total_points}")

    result = {
        "boundary": boundary,
        "boundary_source": "행정동 경계 vuski/admdongkor (CC BY 4.0), 대구 150동 합침",
        "coordinate_order": "[lat, lng]",
        "total_points": total_points,
        "ring_count": len(boundary),
    }

    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"저장: {OUTPUT}")


if __name__ == "__main__":
    main()
