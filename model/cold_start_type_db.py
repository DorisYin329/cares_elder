"""
長者型態優先序的本地資料庫（2026-09-17新增，僅限training_data雛形範圍）。

背景：主管/團隊討論後發現，`intake_interview.py`算出`type_priority`／
`is_new_type_candidate`之後，只是印出來看一下，沒有真的存進任何資料庫；
`demo_intake_priority_range_check.py`能跑，也只是因為它在「同一次執行」裡
剛分類完馬上拿記憶體裡的變數去比對，不是真的「今天存、幾天後另一支程式
讀出來用」。這支檔案補上這一段缺口：一個輕量SQLite，讓LLM訪談算完的
結果可以真的寫進去，之後`daily_cold_start_check.py`可以用另一次獨立的
程式執行，真的從這個DB讀出來用，不再依賴同一個Python行程裡的變數傳遞。

⚠️ 這是`training_data`雛形範圍內自己的資料庫，路徑是
`training_data/data/elder_type_profile.db`，**跟真正在跑的elderly_route
網站完全是兩回事**——那邊有自己獨立的`elderly_route/model/db.py`／
`elderly_route/data/app.db`，長者是預先建好的5筆固定資料，註冊流程也
沒有「新增長者、跑LLM訪談」這一步，兩邊目前完全沒有連在一起。這裡做的
只是讓training_data這個雛形本身「存入DB→讀取DB」這個循環是真的、可以
被獨立驗證的，不是要接進正式網站——要接的話，schema設計可以參考這支
檔案，但實際串接還需要另外規劃、修改elderly_route那邊的程式碼，這不是
這支檔案要處理的範圍。

執行方式：通常不需要單獨執行這支檔案，是給`intake_interview.py`（寫入）
跟`daily_cold_start_check.py`（讀出）匯入使用的模組。
"""

from db_access import get_type_priority, save_type_priority  # noqa: F401  型態登記改存 cares.db 的 elder_type_profile

# 2026-11-18：原本這裡自己管一個 data/elder_type_profile.db，現在型態登記統一放進 cares.db
# （一主兩次六個欄位）。函式名稱和回傳格式不變，呼叫端（train.py、intake_interview.py、
# daily_cold_start_check.py…）不用改。舊的 data/elder_type_profile.db 已不再被讀寫，可保留當備份。
