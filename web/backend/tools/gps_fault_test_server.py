"""OwnTracks 補傳行為實測用「假伺服器」（只在測試時使用，不寫入任何資料庫、不記座標）。
用途：讓手機的 OwnTracks 連到這台，觀察它在 HTTP 5xx／4xx／恢復正常後，是否重送、順序如何、tst 是否保留原定位時間。
用法：python gps_fault_test_server.py [埠=5099] [模式=500]
  模式 500：永遠回 500；模式 400：永遠回 400；模式 ok：回 200 []；模式 flaky：前 3 次回 500，之後回 200 []
畫面只印：收到時間、訊息類型、tst（定位時間）、第幾次嘗試。可用 Ctrl+C 結束。"""
import json, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 5099
MODE = sys.argv[2] if len(sys.argv) > 2 else "500"
n = {"i": 0}
class H(BaseHTTPRequestHandler):
    def do_POST(self):
        n["i"] += 1
        raw = self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 16384))
        try: m = json.loads(raw.decode() or "{}")
        except ValueError: m = {}
        if isinstance(m, list): m = m[0] if m else {}
        code = {"500": 500, "400": 400, "ok": 200}.get(MODE, 500 if n["i"] <= 3 else 200)
        print(time.strftime("%H:%M:%S"), "第", n["i"], "次｜_type=", m.get("_type"), "｜tst=", m.get("tst"), "｜回應", code, flush=True)
        body = b"[]" if code == 200 else b'{"error":"test"}'
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def log_message(self, *a): pass
print(f"假伺服器啟動：埠 {PORT}，模式 {MODE}（Ctrl+C 結束）")
HTTPServer(("0.0.0.0", PORT), H).serve_forever()
