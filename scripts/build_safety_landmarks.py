"""
把「警察服務據點」「老人福利機構」「日照中心／社區長照機構」三份原始開放資料，
整理成地圖要用的安全地標資料（data/safety_landmarks_userdata.json）。

三份原始檔案的資料品質不一樣，處理方式也不同：

    - police.csv（警察服務據點）：原始資料本身就有WGS84經緯度（lon_dd/lat_dd），
      是真實座標，只需要篩掉座標空白的列。

    - elderly.csv（老人福利機構）：原始資料完全沒有座標欄位，只有「行政區」欄位
      （town）。這裡改用「同一個行政區內，警察服務據點真實座標的平均值」當作這個
      行政區的大概位置，再用機構名稱算出一個固定的小偏移（同一個名字永遠偏移到
      同樣的地方，重跑這支程式結果不會變），避免同一區裡好幾家機構疊在同一個點上。

    - 日照中心.csv（日照中心／社區長照機構）：座標欄位雖然存在，但整欄都是0或空的，
      等於沒有座標，處理方式跟elderly.csv一樣，用行政區近似位置＋機構名稱偏移標示。
      另外原始資料裡混了台北市、桃園市的機構，這裡只留地址開頭是「新北市」的。

這兩類「近似位置」的資料，輸出時都會標記 "approx_location": true，
提醒使用的人這不是機構的精確地址位置，只是大概落在哪個行政區。

執行方式（在這個資料夾底下）：
    python scripts/build_safety_landmarks.py
會讀 data/raw/elderly.csv、data/raw/police.csv、data/raw/日照中心.csv，
輸出 data/safety_landmarks_userdata.json
"""

import csv
import hashlib
import json
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"

POLICE_CSV = DATA_DIR / "raw" / "police.csv"
ELDERLY_CSV = DATA_DIR / "raw" / "elderly.csv"
DAYCARE_CSV = DATA_DIR / "raw" / "日照中心.csv"

OUTPUT_PATH = DATA_DIR / "safety_landmarks_userdata.json"

# 新北市29個行政區的正式名稱清單。用「白名單＋字串包含」找地址裡的行政區，
# 比用正規表示式安全：曾經遇過地址裡剛好有路名叫「OO區運路」，
# 正規表示式會把「區」後面多抓一個字，白名單比對就不會有這個問題。
NTPC_DISTRICTS = [
    "板橋區", "三重區", "中和區", "永和區", "新莊區", "新店區", "樹林區", "鶯歌區",
    "三峽區", "淡水區", "汐止區", "瑞芳區", "土城區", "蘆洲區", "五股區", "泰山區",
    "林口區", "深坑區", "石碇區", "坪林區", "三芝區", "石門區", "八里區", "平溪區",
    "雙溪區", "貢寮區", "金山區", "萬里區", "烏來區",
]

# 近似位置的偏移範圍（經緯度），大約幾百公尺內，只是讓同一區裡的多筆資料
# 不要疊在同一個點，不代表真實地址精確度
JITTER_SPREAD = 0.0035


def find_district(address: str) -> str | None:
    for district in NTPC_DISTRICTS:
        if district in address:
            return district

    return None


def jitter(name: str, lat: float, lng: float) -> tuple[float, float]:
    """用機構名稱的MD5雜湊算出一個固定的小偏移，同一個名字每次執行都會偏移到同樣的地方。"""

    digest = hashlib.md5(name.encode("utf-8")).hexdigest()

    offset_lat = (int(digest[0:8], 16) / 0xFFFFFFFF - 0.5) * 2 * JITTER_SPREAD
    offset_lng = (int(digest[8:16], 16) / 0xFFFFFFFF - 0.5) * 2 * JITTER_SPREAD

    return round(lat + offset_lat, 6), round(lng + offset_lng, 6)


def load_police() -> tuple[list[dict], dict[str, tuple[float, float]]]:
    """讀警察服務據點（真實座標），順便算出每個行政區的平均座標，給後面兩類近似定位用。"""

    landmarks = []
    district_points: dict[str, list[tuple[float, float]]] = {}

    with POLICE_CSV.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            lon = row.get("lon_dd", "").strip()
            lat = row.get("lat_dd", "").strip()

            if not lon or not lat:
                continue

            lat_f, lng_f = float(lat), float(lon)
            address = row.get("address", "")
            district = find_district(address)

            landmarks.append({
                "category": "警察服務據點",
                "district": district or "",
                "name": row.get("unit2") or row.get("unit1") or "",
                "address": address,
                "phone": (row.get("tel") or "").replace("\n", " / "),
                "lat": lat_f,
                "lng": lng_f,
            })

            if district:
                district_points.setdefault(district, []).append((lat_f, lng_f))

    district_centroids = {
        district: (
            round(sum(p[0] for p in points) / len(points), 6),
            round(sum(p[1] for p in points) / len(points), 6),
        )
        for district, points in district_points.items()
    }

    return landmarks, district_centroids


def load_elderly(district_centroids: dict[str, tuple[float, float]]) -> list[dict]:
    """讀老人福利機構（沒有座標欄位），用行政區近似位置＋機構名稱偏移標示。"""

    landmarks = []

    with ELDERLY_CSV.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            district = row.get("town", "").strip()
            centroid = district_centroids.get(district)

            if not centroid:
                # 這個行政區在警察資料裡完全沒有據點可以參考位置，就跳過這筆
                continue

            name = row.get("title", "")
            lat, lng = jitter(name, *centroid)

            landmarks.append({
                "category": "老人福利機構",
                "district": district,
                "name": name,
                "address": f"新北市{district}{row.get('address', '')}",
                "phone": row.get("localcallservice", ""),
                "lat": lat,
                "lng": lng,
                "approx_location": True,
            })

    return landmarks


def load_daycare(district_centroids: dict[str, tuple[float, float]]) -> list[dict]:
    """讀日照中心／社區長照機構（座標欄位是空的），一樣用行政區近似位置＋名稱偏移標示。"""

    landmarks = []

    with DAYCARE_CSV.open("r", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            address = row.get("address", "")

            if not address.startswith("新北市"):
                continue

            district = find_district(address)
            centroid = district_centroids.get(district) if district else None

            if not centroid:
                continue

            name = row.get("organizer", "")
            lat, lng = jitter(name, *centroid)

            landmarks.append({
                "category": "日照中心／社區長照機構",
                "district": district,
                "name": name,
                "address": address,
                "phone": row.get("tel", ""),
                "lat": lat,
                "lng": lng,
                "approx_location": True,
            })

    return landmarks


def main() -> None:
    for path in (POLICE_CSV, ELDERLY_CSV, DAYCARE_CSV):
        if not path.exists():
            raise FileNotFoundError(f"找不到 {path}，請確認三份原始CSV都放在 data/raw/ 底下")

    police_landmarks, district_centroids = load_police()
    elderly_landmarks = load_elderly(district_centroids)
    daycare_landmarks = load_daycare(district_centroids)

    all_landmarks = police_landmarks + elderly_landmarks + daycare_landmarks

    payload = {
        "source": (
            "警察服務據點：police.csv（新北市政府警察局，含WGS84座標，真實座標）。"
            "老人福利機構：elderly.csv（新北市老人福利機構名冊，原始資料無座標欄位，"
            "以「同行政區內警察據點的平均座標」＋機構名稱固定偏移近似標示，非精確地址位置）。"
            "日照中心／社區長照機構：日照中心.csv（新北市社區式長照機構，原始座標欄位為空，"
            "同樣以行政區近似位置＋名稱固定偏移標示，非精確地址位置；只保留地址開頭為新北市的機構）。"
        ),
        "landmarks": all_landmarks,
    }

    OUTPUT_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    counts = {}
    for item in all_landmarks:
        counts[item["category"]] = counts.get(item["category"], 0) + 1

    print(f"共產生 {len(all_landmarks)} 筆安全地標")
    for category, count in counts.items():
        print(f"　{category}：{count} 筆")
    print(f"已寫入：{OUTPUT_PATH.resolve()}")


if __name__ == "__main__":
    main()
