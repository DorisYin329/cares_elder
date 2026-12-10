"""共用的OpenAI呼叫邏輯（2026-09-29抽出，回應「整個系統有沒有可能更精簡」
的討論結論）。

背景：`intake_interview.py`、`llm_daily_summary.py`、
`review_new_type_candidates.py`（後者裡有兩個函式）總共4個地方，原本都各自
寫一模一樣的「檢查OPENAI_API_KEY有沒有設定→檢查openai套件有沒有裝→呼叫
`client.chat.completions.create()`→拿掉LLM偶爾多包的markdown code block
→`json.loads()`解析」樣板。這段邏輯完全相同，散落4個地方的風險是：以後
如果要調整（例如當初把Anthropic改接OpenAI時），很容易漏改某一處而不自知。
抽出來共用之後，這類技術層面的調整只需要改這一支檔案。

⚠️ 這支檔案只負責「怎麼呼叫OpenAI、怎麼解析回傳的JSON」這個共用的技術
細節，刻意不放：
  - 任何SYSTEM_PROMPT內容（每支呼叫的腳本自己的判斷邏輯、規則，本來就
    該留在各自的檔案裡，才看得出那支程式到底在做什麼判斷）
  - 任何`_mock_xxx()`備援邏輯（同上，各自腳本自己的規則式替代邏輯）
  - 呼叫完之後的後續驗證（例如`intake_interview.py`的
    `_warn_if_result_violates_rules()`，是那支腳本特有的規則檢查，不屬於
    「怎麼打這通API」這件事，仍然留在呼叫方自己處理）
只集中管理「怎麼打這通OpenAI API、怎麼把回傳文字解析成dict」這一段重複的
管線本身。
"""

import json
import os
import re
from pathlib import Path
from typing import Callable


def _get_api_key() -> str:
    """金鑰來源優先順序：環境變數OPENAI_API_KEY → 專案外的
    ~/Documents/openai_api_key.txt（整個檔案內容就是金鑰，放在專案資料夾外，
    避免被專案資料夾的存取範圍看到）→ model/api_key_local.py。
    """

    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if key:
        return key

    external_key_file = Path.home() / "Documents" / "openai_api_key.txt"
    try:
        key = external_key_file.read_text(encoding="utf-8").strip()
    except OSError:
        key = ""
    if key:
        return key

    try:
        from api_key_local import OPENAI_API_KEY
    except ImportError:
        return ""

    return (OPENAI_API_KEY or "").strip()


def call_openai_json(
    system_prompt: str | None,
    user_prompt: str,
    model: str,
    max_tokens: int,
    mock_fallback: Callable[[], dict],
    feature_label: str = "這個功能",
) -> dict:
    """呼叫OpenAI的Chat Completions API，回傳解析後的dict。

    如果沒有設定OPENAI_API_KEY、或沒有安裝openai套件，會印出警告並改呼叫
    `mock_fallback()`（呼叫方自己的規則式替代邏輯），不會噴例外中斷整支
    程式——這是延續原本4個呼叫點本來就有的行為，只是集中管理，行為完全
    沒變。

    參數：
        system_prompt：組好的system prompt文字（呼叫方自己用.format()填好
            所有變數之後傳進來，這支函式不處理prompt內容本身）。傳`None`
            時只會送出單一則"role":"user"訊息，不會附加system訊息——這是
            為了讓`llm_daily_summary.py`原本「整段prompt都塞在單一user
            訊息裡、沒有另外的system訊息」的呼叫方式維持完全不變，避免
            抽出共用函式時，意外改變訊息結構導致LLM回應品質跟著變化
            （訊息結構本身已經是實測驗證過的行為，不應該在重構時順便改掉）。
        user_prompt：組好的user prompt文字。
        model：要用的模型名稱，例如"gpt-4o-mini"。
        max_tokens：這次呼叫的max_tokens上限。
        mock_fallback：無參數的函式（呼叫方自己用lambda或functools.partial
            綁好參數），在沒有金鑰或沒裝套件時會被呼叫，取代真正的LLM呼叫。
            回傳格式必須跟真正LLM解析出來的dict格式一致，呼叫方才能無縫
            接住。
        feature_label：印警告訊息時，用來說明「這是在展示哪個功能的預期
            輸出格式」，方便看log的人分辨是哪一支程式的警告。

    回傳：解析後的dict（來自真正的LLM回應，或mock_fallback()的回傳值）。
    """

    api_key = _get_api_key()

    if not api_key:
        print(f"⚠️ 尚未設定OPENAI_API_KEY（環境變數或model/api_key_local.py），改用mock邏輯展示{feature_label}預期輸出格式（非真實LLM判斷）")
        return mock_fallback()

    try:
        import openai
    except ImportError:
        print(f"⚠️ 尚未安裝openai套件（pip install openai），改用mock邏輯展示{feature_label}預期輸出格式")
        return mock_fallback()

    client = openai.OpenAI(api_key=api_key)

    if system_prompt is None:
        messages = [{"role": "user", "content": user_prompt}]
    else:
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]

    response = client.chat.completions.create(
        model=model,
        max_tokens=max_tokens,
        messages=messages,
    )

    raw_text = response.choices[0].message.content
    return parse_llm_json_response(raw_text)


def parse_llm_json_response(raw_text: str) -> dict:
    """解析LLM回傳的JSON文字，容錯處理LLM偶爾會多包一層markdown code block的情況。

    獨立成一個函式（不只是`call_openai_json()`內部的一步），是因為
    `llm_daily_summary.py`的呼叫方式跟其他3處不太一樣：它的`user_prompt`
    要合併system內容成單一個"role":"user"訊息（沿用它原本的呼叫方式，這裡
    不強行統一成一致的訊息格式，避免動到已經驗證過的prompt行為），所以沒有
    直接使用`call_openai_json()`，但一樣需要這段解析邏輯。
    """

    cleaned = re.sub(r"^```(json)?|```$", "", raw_text.strip(), flags=re.MULTILINE).strip()

    try:
        return json.loads(cleaned)
    except json.JSONDecodeError as error:
        raise ValueError(f"LLM回傳的內容不是合法JSON，請檢查prompt或重試：{error}\n原始內容：{raw_text}")


# ---------------------------------------------------------------------------
# 2026-12-01 新增（每日摘要優化用）：分開傳 system／user、可設 temperature／timeout、
# 回傳 token 用量，並用不同的例外區分「沒有金鑰」「API 呼叫失敗」「回傳格式錯誤」。
# 既有 call_openai_json() 完全不動，入住訪談等其他功能行為不變。
# 錯誤訊息只含例外類型與 HTTP 狀態碼，不含金鑰或請求內容。
# ---------------------------------------------------------------------------
class LLMUnavailable(RuntimeError):
    """沒有金鑰或沒有安裝 openai 套件（開發環境）。"""


class LLMCallError(RuntimeError):
    """API 呼叫本身失敗（網路、逾時、額度、伺服器錯誤…）。"""


class LLMFormatError(ValueError):
    """API 有回應，但內容不是合法 JSON。"""

    def __init__(self, message: str, usage: dict | None = None):
        super().__init__(message)
        self.usage = usage or {}


def call_openai_chat_json(
    system_prompt: str,
    user_prompt: str,
    model: str,
    max_tokens: int,
    temperature: float | None = None,
    timeout: float | None = None,
    json_mode: bool = True,
    client=None,
) -> tuple[dict, dict]:
    """呼叫 Chat Completions，回傳 (解析後的 dict, {"input_tokens", "output_tokens"})。

    client 可注入（測試用）；沒注入時用 _get_api_key() 取得金鑰建立 OpenAI client。
    不做自動重試（max_retries=0），重試策略由呼叫方決定。
    """
    if client is None:
        api_key = _get_api_key()
        if not api_key:
            raise LLMUnavailable("尚未設定 OPENAI_API_KEY")
        try:
            import openai
        except ImportError as error:
            raise LLMUnavailable("尚未安裝 openai 套件") from error
        client = openai.OpenAI(api_key=api_key, timeout=timeout, max_retries=0)

    kwargs = {"model": model, "max_tokens": max_tokens,
              "messages": [{"role": "system", "content": system_prompt}, {"role": "user", "content": user_prompt}]}
    if temperature is not None:
        kwargs["temperature"] = temperature
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}

    try:
        response = client.chat.completions.create(**kwargs)
    except Exception as error:  # noqa: BLE001 - 只留類型與狀態碼，避免把請求內容或金鑰寫進 log
        code = getattr(error, "status_code", None)
        raise LLMCallError(f"{type(error).__name__}" + (f"（HTTP {code}）" if code else "")) from None

    usage = getattr(response, "usage", None)
    usage_info = {"input_tokens": getattr(usage, "prompt_tokens", None), "output_tokens": getattr(usage, "completion_tokens", None)}
    raw_text = response.choices[0].message.content or ""
    try:
        parsed = parse_llm_json_response(raw_text)
    except ValueError as error:
        raise LLMFormatError("回傳內容不是合法 JSON", usage_info) from None
    return parsed, usage_info
