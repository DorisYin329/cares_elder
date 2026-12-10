"""首頁通知重點（notif_brief）測試：樣本＋資料庫內所有已發送通知（唯讀）。"""
import re, sqlite3, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import notif_brief as NB

ok = fail = 0
def chk(name, cond):
    global ok, fail
    print(("PASS " if cond else "FAIL ") + name); ok += cond; fail += (not cond)

S = NB.summarize
chk("空白且無任何原因→None", S("", "批次")["brief"] is None and S(None, "批次")["brief"] is None and S("  ", "即時")["brief"] is None)
chk("空白但有同日分析原因→用該原因", S("", "批次", None, "路線偏移比平常非常多：平常大約86公尺，這次是246公尺")["brief"] == "活動路線明顯偏離平常範圍")
chk("空白但有即時警示原因→用該原因", S("", "即時", None, "不熟悉地點停留超過40分鐘門檻")["brief"] == "在陌生地點停留過久")
chk("即時警示保留性質", S("即時通知：10:20 不熟悉地點停留超過40分鐘門檻（離家約 1.8 公里）", "即時") == {"kind": "realtime", "brief": "在陌生地點停留過久"})
chk("即時：距離過遠", S("即時通知：09:10 ⚠️ 即時警示（距離提早觸發）：距離家已達2.5公里（…）（離家約 2.5 公里）", "即時")["brief"] == "外出距離超過平常活動範圍")
c1 = S("（後續更新：10:20曾即時通知您不熟悉地點停留超過40分鐘門檻，但當天整體資料分析後，風險等級為正常，看起來只是虛驚一場，不需要特別擔心）", "批次", "x")
chk("更正通知保留性質與原因", c1["kind"] == "correction" and "更正" in c1["brief"] and "陌生地點停留過久" in c1["brief"])
b = S("E001 2026-07-05：偵測到異常（高風險）— 陌生地點：今天去了平常不會去的地方；路線偏移比平常非常多：平常大約86公尺，這次是310公尺", "批次")
chk("批次：陌生地點＋路線，白話且不含數值", b["brief"] == "前往不熟悉的地點，活動路線明顯偏離平常範圍" and not re.search(r"\d", b["brief"]))
chk("外出時間早→出門時間提早", S("E001 2026-07-05：偵測到異常（高風險）— 外出時間比平常很早：平常大約8:13，這次是5:06", "批次")["brief"] == "出門時間較平常明顯提早")
chk("在外時間多→外出時間延長", "外出時間明顯延長" in S("E001 2026-07-05：偵測到異常（中風險）— 在外時間比平常非常多：平常大約128分鐘，這次是352分鐘", "批次")["brief"])
chk("程度『有點』→略", "略" in S("E001 2026-07-05：偵測到異常（低風險）— 停留時間比平常有點多：平常大約5分鐘，這次是9分鐘", "批次")["brief"])
chk("降級說明不進重點", "信心" not in S("E001 2026-07-01：偵測到異常（中風險）— 停留時間比平常非常多：平常大約5分鐘，這次是9分鐘（風險等級已從高風險降為中風險：偵測到的模式與「停留過久」高度相似（信心80%），較可能）", "批次")["brief"])
chk("連續異常補在第二項", S("E001 2026-07-05：偵測到異常（高風險）— 路線偏移比平常非常多：平常大約8公尺，這次是3公尺；已連續3天出現異常，即使單日…", "批次")["brief"] == "活動路線明顯偏離平常範圍，連續3天出現異常活動")
chk("與家屬登記不符", "外出行程與家屬登記內容不符" in S("E001 2026-07-05：偵測到異常（低風險）— 停留時間比平常非常多：平常大約5分鐘，這次是9分鐘（家屬有登記今天為改期，但登記內容跟實際行為對不太起來：登記說會去「診所」…）", "批次")["brief"])
chk("未知格式不猜測、不空白", S("某種新格式；其他", "批次")["brief"] == "某種新格式")

# ---- 2026-12-04 新版白話通知內文（common.build_notification_text 等）與首頁重點的一致性
sys.path.append(str(Path(__file__).resolve().parents[2] / "model"))
import common as C
R1 = "陌生地點：今天去了平常不會去的地方"
R2 = "路線偏移比平常非常多：平常大約86公尺，這次是310公尺"
R3 = "外出時間比平常很早：平常大約08:13，這次是05:06"
R4 = "在外時間比平常很少：平常大約128分鐘，這次是7分鐘"
n1 = C.build_notification_text("E001", "2026-07-05", [R1, R2], "高風險", 0)
chk("新版內文：短句＋精簡數值", n1 == "E001 2026-07-05：高風險。前往不熟悉的地點；活動路線明顯偏離平常範圍（平常約86公尺，今天310公尺）。")
chk("新版內文比舊版短", len(n1) < 70)
n2 = C.build_notification_text("E001", "2026-07-05", [R2, R3, R4], "高風險", 3)
chk("新版內文：最多 2 項＋另有 N 項＋連續異常", "另有1項變化" in n2 and "已連續3天出現異常" in n2 and R4.split("：")[0] not in n2)
chk("新版內文：沒有原因時不留白", "整體活動和平常不同" in C.build_notification_text("E001", "2026-07-05", [], "低風險", 0))
chk("首頁重點讀得懂新版內文（批次）", S(n1, "批次")["brief"] == "前往不熟悉的地點，活動路線明顯偏離平常範圍")
chk("首頁重點讀得懂新版內文（連續異常）", S(n2, "批次")["brief"] == "活動路線明顯偏離平常範圍，連續3天出現異常活動")
rt = {"alert_time": "10:20", "reason": "不熟悉地點停留超過40分鐘門檻"}
mg = C.merge_notification_with_realtime_alert(n1, "高風險", rt)
mb = S(mg, "批次")
chk("新版接續即時警示", mb["kind"] == "followup" and mb["brief"] == "前往不熟悉的地點，活動路線明顯偏離平常範圍")
cc = S(C.merge_notification_with_realtime_alert("", "正常", rt), "批次", "x")
chk("新版更正通知", cc["kind"] == "correction" and "在陌生地點停留過久" in cc["brief"] and "更正" in cc["brief"] and "正常" in cc["brief"])
chk("新版即時通知文字", S("即時通知：10:20 在陌生地點停留過久（離家約 1.8 公里）", "即時")["brief"] == "在陌生地點停留過久")

db = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "data" / "cares_web.db")
c = sqlite3.connect(f"file:{db}?mode=ro", uri=True); c.row_factory = sqlite3.Row
rows = c.execute("select message,source,correction_of from notifications where status='已發送'").fetchall()
res = [S(r["message"], r["source"], r["correction_of"]) for r in rows]
chk(f"全部 {len(rows)} 筆都有重點", all(x["brief"] for x in res))
chk("全部 ≤30 字", all(len(x["brief"]) <= 30 for x in res))
chk("全部不含長者編號／日期／統計數字（連續天數除外）", not any(re.search(r"E\d{3}|\d{4}-\d{2}-\d{2}|\d+(分鐘|公尺|公里|%)", x["brief"]) for x in res))
chk("全部都不是「風險等級通知」這種通用句", not any("點擊查看" in x["brief"] for x in res))
chk("即時與更正的 kind 與資料欄位一致", all((x["kind"] == "realtime") == (r["source"] == "即時") for x, r in zip(res, rows)) and all((x["kind"] == "correction") == bool(r["correction_of"]) for x, r in zip(res, rows) if r["source"] != "即時"))
print(f"{ok} 項通過" if not fail else f"{fail} 項失敗")
sys.exit(1 if fail else 0)
