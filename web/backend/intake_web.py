"""入住訪談網頁化：驗證問答 → 呼叫 LLM（沿用 model/intake_interview.py 已驗證的提示詞）→ 檢查結果 → 寫入資料庫。

設計重點
- 提示詞、問題、型態描述全部沿用 model/intake_interview.py，不在這裡重寫（避免兩邊不一致）。
- 沒有金鑰、API 失敗、回傳格式不符時一律回報錯誤、不寫入資料庫；網頁端不使用 mock 備援，
  因為把「模擬判斷」存成長者的真實型態會誤導之後的冷啟動。
- 金鑰只由 model/llm_client.py 讀取；這裡不讀取、不記錄、不回傳金鑰內容。
- 寫入：elder_type_profile（同一位長者重做會覆蓋，首次時間保留）、疑似新型態時另寫 new_type_candidates。
"""
import json
import re
import sys
import uuid
from pathlib import Path

MODEL_DIR = Path(__file__).resolve().parents[2] / "model"
MODEL = "gpt-4o-mini"
MAX_ANSWER = 600
MIN_FILLED = 2          # 至少回答幾題
MIN_TOTAL_CHARS = 30    # 全部回答至少幾字（太短 LLM 只能亂猜）
GENERIC_NAMES = {"", "待審", "待審型態"}


class AnswerError(ValueError):
    """使用者填寫的內容不合格（400）。"""


class LLMNotConfigured(RuntimeError):
    """沒有金鑰或沒裝 openai 套件（503）。"""


class LLMFailed(RuntimeError):
    """API 呼叫失敗或回傳不是合法 JSON（502）。"""


class ResultInvalid(RuntimeError):
    """LLM 有回應，但內容不符合規則，不存檔（502）。"""


def _modules():
    p = str(MODEL_DIR)
    if p not in sys.path:
        sys.path.append(p)          # 放最後，避免蓋掉後端自己的模組
    import intake_interview as I
    import llm_client as L
    import type_profile as T
    return I, L, T


def questions() -> list[dict]:
    I, _, _ = _modules()
    return [dict(q) for q in I.INTERVIEW_QUESTIONS]


def llm_available() -> bool:
    """只回答「能不能呼叫」，不回傳金鑰內容。"""
    try:
        _, L, _ = _modules()
        if not L._get_api_key():
            return False
        import openai  # noqa: F401
        return True
    except Exception:
        return False


_PII = [
    (re.compile(r"(?<![A-Za-z0-9])[A-Za-z][12]\d{8}(?!\d)"), "身分證字號"),
    (re.compile(r"(?<!\d)09\d{2}[- ]?\d{3}[- ]?\d{3}(?!\d)"), "手機號碼"),
    (re.compile(r"(?<!\d)0\d{1,2}[- ]\d{6,8}(?!\d)"), "電話號碼"),
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "Email"),
]


def validate_answers(raw) -> dict:
    if not isinstance(raw, dict):
        raise AnswerError("請求格式錯誤")
    keys = [q["key"] for q in questions()]
    out = {}
    for k in keys:
        v = raw.get(k, "")
        if v is None:
            v = ""
        if not isinstance(v, str):
            raise AnswerError("回答內容格式錯誤")
        v = v.strip()
        if len(v) > MAX_ANSWER:
            raise AnswerError(f"每題最多 {MAX_ANSWER} 字")
        for pat, name in _PII:
            if pat.search(v):
                raise AnswerError(f"請勿在回答中填寫{name}等個人識別資料")
        if v:
            out[k] = v
    if len(out) < MIN_FILLED:
        raise AnswerError(f"請至少回答 {MIN_FILLED} 題")
    if sum(len(v) for v in out.values()) < MIN_TOTAL_CHARS:
        raise AnswerError("回答太簡短，請再多描述一些生活習慣")
    return out



def existing_candidates(conn) -> list[dict]:
    """
    統計目前有效的新生活型態候選。
    同一位長者只採計最新一次候選結果，
    排除 mock、已否決及不再屬於新型態的長者。
    """

    rows = conn.execute(
        """
        WITH latest_candidates AS (
            SELECT
                n.*,
                ROW_NUMBER() OVER (
                    PARTITION BY n.elder_id
                    ORDER BY n.date DESC, n.rowid DESC
                ) AS rn
            FROM new_type_candidates n
            WHERE n.is_mock = 0
        ),
        active_candidates AS (
            SELECT n.*
            FROM latest_candidates n
            JOIN elder_type_profile p
                ON p.elder_id = n.elder_id
            WHERE n.rn = 1
              AND p.is_new_type_candidate = 1
              AND n.review_status = '未審'
              AND n.candidate_type_name NOT IN ('', '未命名')
        )
        SELECT
            candidate_type_name AS name,
            COUNT(DISTINCT elder_id) AS c,
            MAX(new_type_observation) AS example_observation
        FROM active_candidates
        GROUP BY candidate_type_name
        ORDER BY c DESC
        """
    ).fetchall()

    return [
        {
            "candidate_type_name": r["name"],
            "count": r["c"],
            "example_observation": r["example_observation"] or ""
        }
        for r in rows
    ]



def build_prompts(conn, answers: dict) -> tuple[str, str]:
    I, _, _ = _modules()

    system = I.SYSTEM_PROMPT.format(
        type_descriptions=I.build_type_descriptions_block(),
        existing_candidate_types="本次訪談請獨立辨識生活型態，不參考歷史候選名稱。"
    )

    return system, I.build_interview_prompt(answers)



def check_result(raw) -> dict:
    """驗證 LLM 回傳的生活型態及權重。"""
    import math

    I, _, T = _modules()
    from population_profiles import TYPE_NAMES

    if not isinstance(raw, dict):
        raise ResultInvalid("回傳不是物件")

    is_new = raw.get("is_new_type_candidate")

    tp = raw.get("type_priority")

    if not isinstance(tp, list):
        raise ResultInvalid("型態清單格式錯誤")

    if not 1 <= len(tp) <= 3:
        raise ResultInvalid("型態數量必須介於 1～3 個")

    formal_types = set(TYPE_NAMES)
    unknown_types = set()

    # 複製資料，避免直接修改原始 LLM 回傳
    tp = [dict(it) if isinstance(it, dict) else it for it in tp]

    for it in tp:
        if not isinstance(it, dict):
            raise ResultInvalid("型態格式錯誤")

        t = it.get("type")

        if not isinstance(t, str) or not t.strip():
            raise ResultInvalid("型態名稱格式錯誤")

        t = t.strip()
        it["type"] = t

        if t not in formal_types:
            unknown_types.add(t)

    # 目前資料庫僅支援一個新候選型態
    if len(unknown_types) > 1:
        raise ResultInvalid("出現多個未知候選型態")

    # 由實際型態名稱判斷是否為新型態
    is_new = bool(unknown_types)
    name = ""

    if is_new:
        original_name = next(iter(unknown_types))

        name = original_name.replace(
            "（待審）", ""
        ).replace(
            "(待審)", ""
        ).strip()

        if (
            not name
            or name in GENERIC_NAMES
            or name in formal_types
            or not name.endswith("型")
            or len(name + "（待審）") > 40
        ):
            raise ResultInvalid("候選型態名稱不完整")

        name += "（待審）"

        for it in tp:
            if it["type"] == original_name:
                it["type"] = name

    # LLM 宣告有新型態，卻沒有提供對應權重
    # 不自行補造型態及權重
    elif raw.get("is_new_type_candidate") is True or raw.get(
        "candidate_type_name"
    ):
        raise ResultInvalid("候選型態未納入權重分配")

    allowed_types = set(formal_types)

    if is_new:
        allowed_types.add(name)

    print(
        "[Python 新型態旗標]", is_new,
        flush=True
    )

    print(
        "[Python 候選型態名稱]", name,
        flush=True
    )

    items = []
    seen = set()

    for it in tp:
        if not isinstance(it, dict):
            raise ResultInvalid("型態格式錯誤")

        t = it.get("type")
        w = it.get("weight")

        if not isinstance(t, str):
            raise ResultInvalid("型態名稱格式錯誤")

        if t not in allowed_types:
            if not is_new:
                raise ResultInvalid(
                    f"型態「{t}」不屬於正式既有型態，"
                    "但 is_new_type_candidate 為 false"
                )

            raise ResultInvalid(
                f"型態「{t}」與候選型態名稱不一致"
            )

        if (
            isinstance(w, bool)
            or not isinstance(w, (int, float))
            or not math.isfinite(w)
            or not 0.001 <= w <= 1
        ):
            raise ResultInvalid("型態權重不合法")

        if t in seen:
            raise ResultInvalid("型態重複")

        seen.add(t)

        items.append({
            "type": t,
            "weight": float(w),
        })

    if is_new and name not in seen:
        raise ResultInvalid("候選型態未納入權重分配")

    total = sum(item["weight"] for item in items)

    if not math.isclose(total, 1.0, abs_tol=0.001):
        raise ResultInvalid("型態權重加總必須為 1")

    obs = str(
        raw.get("new_type_observation") or ""
    ).strip()[:500]

    prof = raw.get("personal_cold_start_profile")

    if not isinstance(prof, dict):
        prof = None

    return {
        "type_profile": T.make_type_profile(items),
        "is_new_type_candidate": is_new,
        "candidate_type_name": name,
        "new_type_observation": obs,
        "personal_cold_start_profile": prof,
        "reasoning": str(
            raw.get("reasoning") or ""
        ).strip()[:300],
    }




def classify(conn, answers: dict, caller=None) -> dict:
    _, L, _ = _modules()
    system, user = build_prompts(conn, answers)
    fn = caller or L.call_openai_chat_json

    try:
        raw, _usage = fn(
            system, user, MODEL, 1024, timeout=40
        )
    except L.LLMUnavailable as e:
        print("[LLM 未設定]", type(e).__name__, flush=True)
        raise LLMNotConfigured(str(e)) from None

    except (L.LLMCallError, L.LLMFormatError) as e:
        print("[LLM 呼叫或格式錯誤]",
              type(e).__name__, flush=True)
        raise LLMFailed(str(e)) from None

    try:
        print("[LLM 回傳資料類型]", type(raw).__name__, flush=True)

        if isinstance(raw, dict):
            print("[LLM 回傳欄位]", list(raw.keys()), flush=True)
            print("[LLM 型態權重]", raw.get("type_priority"), flush=True)
            print("[LLM 新型態旗標]",
                  raw.get("is_new_type_candidate"), flush=True)

        result = check_result(raw)
        print(
            "[LLM 正規化後型態]",
            result["type_profile"],
            flush=True
        )
        print("[LLM 驗證成功]", flush=True)
        return result

    except ResultInvalid as e:
        print("[LLM 驗證失敗]", str(e), flush=True)
        raise



def save(conn, elder_uuid: str, cls: dict, answers: dict, ts: str, today: str) -> None:
    f = cls["type_profile"]
    print("[DB 準備儲存型態]", f, flush=True)
    prof = cls["personal_cold_start_profile"]
    conn.execute(
        """INSERT INTO elder_type_profile (elder_id, primary_type, primary_weight, secondary_type_1, secondary_weight_1,
            secondary_type_2, secondary_weight_2, is_new_type_candidate, personal_cold_start_profile,
            new_type_observation, interview_text, llm_model, created_at, updated_at)
           VALUES (:id,:primary_type,:primary_weight,:secondary_type_1,:secondary_weight_1,:secondary_type_2,:secondary_weight_2,
            :new,:profile,:obs,:text,:model,:now,:now)
           ON CONFLICT(elder_id) DO UPDATE SET primary_type=excluded.primary_type, primary_weight=excluded.primary_weight,
            secondary_type_1=excluded.secondary_type_1, secondary_weight_1=excluded.secondary_weight_1,
            secondary_type_2=excluded.secondary_type_2, secondary_weight_2=excluded.secondary_weight_2,
            is_new_type_candidate=excluded.is_new_type_candidate, personal_cold_start_profile=excluded.personal_cold_start_profile,
            new_type_observation=excluded.new_type_observation, interview_text=excluded.interview_text,
            llm_model=excluded.llm_model, updated_at=excluded.updated_at""",
        {"id": elder_uuid, **f, "new": 1 if cls["is_new_type_candidate"] else 0,
         "profile": json.dumps(prof, ensure_ascii=False) if prof is not None else None,
         "obs": cls["new_type_observation"], "text": json.dumps(answers, ensure_ascii=False), "model": MODEL, "now": ts})
    if cls["is_new_type_candidate"]:
        conn.execute(
            """INSERT INTO new_type_candidates (candidate_id, elder_id, date, primary_type, primary_weight, secondary_type_1, secondary_weight_1,
                secondary_type_2, secondary_weight_2, candidate_type_name, new_type_observation, is_mock)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,0)""",
            (str(uuid.uuid4()), elder_uuid, today, f["primary_type"], f["primary_weight"], f["secondary_type_1"], f["secondary_weight_1"],
             f["secondary_type_2"], f["secondary_weight_2"], cls["candidate_type_name"], cls["new_type_observation"]))


def profile_view(conn, elder_uuid: str):
    """回傳給前端的生活型態及新型態候選摘要。"""
    r = conn.execute(
        "select * from elder_type_profile where elder_id=?",
        (elder_uuid,)
    ).fetchone()

    if not r:
        return None

    types = [
        {"type": r[t], "weight": r[w]}
        for t, w in (
            ("primary_type", "primary_weight"),
            ("secondary_type_1", "secondary_weight_1"),
            ("secondary_type_2", "secondary_weight_2")
        )
        if r[t] is not None and r[t] != "待審型態"
    ]

    model = r["llm_model"] or ""

    kind, label = (
        ("llm", "AI 判斷")
        if model == MODEL
        else (
            "other",
            "模擬資料推算（非 AI 判斷）"
            if "模擬" in model
            else "舊資料匯入（非 AI 判斷）"
        )
    )

    answers = None

    if r["interview_text"]:
        try:
            answers = json.loads(r["interview_text"])
        except ValueError:
            answers = None

    is_new = bool(r["is_new_type_candidate"])
    candidate_name = None
    observation = None

    if is_new:
        candidate = conn.execute(
            """
            SELECT candidate_type_name, new_type_observation
            FROM new_type_candidates
            WHERE elder_id = ?
              AND is_mock = 0
            ORDER BY date DESC, rowid DESC
            LIMIT 1
            """,
            (elder_uuid,)
        ).fetchone()

        if candidate:
            candidate_name = candidate["candidate_type_name"]
            observation = candidate["new_type_observation"]

        if not observation:
            observation = r["new_type_observation"]

    return {
        "types": types,
        "is_new_type_candidate": is_new,
        "candidate_type_name": candidate_name,
        "new_type_observation": observation,
        "source": kind,
        "source_label": label,
        "updated_at": r["updated_at"],
        "answers": answers
    }
