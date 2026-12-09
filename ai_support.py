"""チケットの中で、お客様の質問にAIが答える。

無料枠のあるAIを Gemini → Groq → Mistral → OpenRouter の順に試し、上限などで失敗したら次に切り替える。
無料枠が全部使えなくなったときだけ、最後に Claude（有料・Haiku 5.5）で答える。
使うのは、環境変数にキーが入っているものだけ。

環境変数
  GEMINI_API_KEY / GROQ_API_KEY / MISTRAL_API_KEY / OPENROUTER_API_KEY : 各サービスのキー（ないものは使わない）
  GEMINI_MODEL / GROQ_MODEL / MISTRAL_MODEL / OPENROUTER_MODEL         : 使うモデル（ふつうは入れなくてよい）
  ANTHROPIC_API_KEY : Claude のキー（最後の予備。お金がかかる）
  CLAUDE_MODEL      : Claude のモデル（ふつうは入れなくてよい。決まりは claude-haiku-5-5）

モデルはサービス側でよく廃止される。指定したモデルが無くなっていたら、
サービスが案内する後継や、いま使えるモデルの一覧から自動で選び直す。
"""

import logging
import os
import re
import time

import aiohttp

try:
    import anthropic
except ImportError:   # まだ入っていなければ Claude は使わない（ほかのAIはそのまま動く）
    anthropic = None

logger = logging.getLogger("SupportBot.AI")

TIMEOUT = aiohttp.ClientTimeout(total=40)
MAX_OUTPUT_TOKENS = 2048          # 考える分を使うモデルでも答えが途中で切れないよう、多めにとる
DISABLE_SECONDS = 15 * 60         # キーや契約の問題で使えないAIは、しばらく飛ばす（お客様を待たせない）

_chosen_models = {}               # 自動で選び直したモデル（サービス名 → モデル名）
_disabled_until = {}              # 一時的に飛ばすAI（サービス名 → 時刻）
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL)
_warned_no_sdk = False


class _ModelGone(Exception):
    """指定したモデルが無い・使えない。"""


class _Unusable(Exception):
    """キー・契約の問題で、このAIは今は使えない。"""


def _key(name):
    """環境変数のキー。前後の空白・引用符・「Bearer 」が混ざっていても取り除く。"""
    value = (os.getenv(name) or "").strip().strip('"').strip("'").strip()
    if value.lower().startswith("bearer "):
        value = value[7:].strip()
    return value


def _providers():
    providers = []
    if _key("GEMINI_API_KEY"):
        providers.append(("Gemini", _ask_gemini))
    if _key("GROQ_API_KEY"):
        providers.append(("Groq", _ask_groq))
    if _key("MISTRAL_API_KEY"):
        providers.append(("Mistral", _ask_mistral))
    if _key("OPENROUTER_API_KEY"):
        providers.append(("OpenRouter", _ask_openrouter))
    # Claude は有料なので、必ず最後（無料枠のAIが全部だめだったときだけ）
    if _key("ANTHROPIC_API_KEY"):
        if anthropic is not None:
            providers.append(("Claude", _ask_claude))
        else:
            global _warned_no_sdk
            if not _warned_no_sdk:
                _warned_no_sdk = True
                logger.warning("ANTHROPIC_API_KEY はありますが、anthropic が入っていないので Claude は使いません"
                               "（requirements.txt から入れ直してください）。")
    return providers


def ai_enabled():
    return bool(_providers())


def _model(name, env, default):
    return _chosen_models.get(name) or (os.getenv(env) or "").strip() or default


def _check_status(name, status, data):
    if status == 200:
        return
    text = str(data)[:300]
    if status in (401, 402, 403):
        raise _Unusable(f"{status}: {text}")
    if status == 404 or "model_not_found" in text or "does not exist" in text:
        raise _ModelGone(text)
    raise RuntimeError(f"{status}: {text}")


# ---- Gemini ----

async def _ask_gemini(session, system, history):
    model = _model("Gemini", "GEMINI_MODEL", "gemini-3.5-flash-lite")
    try:
        return await _gemini_once(session, model, system, history)
    except _ModelGone as error:
        # 「models/xxx を使ってください」と後継が案内されていれば、それに切り替える
        match = re.search(r"use models/([\w.\-]+)", str(error))
        if not match or match.group(1) == model:
            raise
        _chosen_models["Gemini"] = match.group(1)
        logger.warning("Geminiのモデル %s が使えないため、%s に切り替えます。", model, match.group(1))
        return await _gemini_once(session, match.group(1), system, history)


async def _gemini_once(session, model, system, history):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": system}]},
        "contents": [
            {"role": "model" if role == "assistant" else "user", "parts": [{"text": text}]}
            for role, text in history
        ],
        "generationConfig": {"maxOutputTokens": MAX_OUTPUT_TOKENS, "temperature": 0.4},
    }
    headers = {"x-goog-api-key": _key("GEMINI_API_KEY")}
    async with session.post(url, json=payload, headers=headers) as resp:
        data = await resp.json(content_type=None)
        _check_status("Gemini", resp.status, data)
    parts = data["candidates"][0]["content"]["parts"]
    return "".join(p.get("text", "") for p in parts if not p.get("thought"))


# ---- OpenAI と同じ形のAI（Groq・Mistral・OpenRouter） ----

async def _ask_openai_style(session, name, base_url, key, model, system, history, extra_headers=None,
                            pick_model=None):
    try:
        return await _openai_once(session, base_url, key, model, system, history, extra_headers)
    except _ModelGone:
        if pick_model is None:
            raise
        new_model = await _pick_available_model(session, base_url, key, extra_headers, pick_model)
        if not new_model or new_model == model:
            raise
        _chosen_models[name] = new_model
        logger.warning("%sのモデル %s が使えないため、%s に切り替えます。", name, model, new_model)
        return await _openai_once(session, base_url, key, new_model, system, history, extra_headers)


async def _openai_once(session, base_url, key, model, system, history, extra_headers):
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": system}]
                    + [{"role": role, "content": text} for role, text in history],
        "max_tokens": MAX_OUTPUT_TOKENS,
        "temperature": 0.4,
    }
    headers = {"Authorization": f"Bearer {key}", **(extra_headers or {})}
    async with session.post(f"{base_url}/chat/completions", json=payload, headers=headers) as resp:
        data = await resp.json(content_type=None)
        _check_status(model, resp.status, data)
    content = data["choices"][0]["message"].get("content") or ""
    return _THINK_RE.sub("", content)


async def _pick_available_model(session, base_url, key, extra_headers, pick_model):
    """いま使えるモデルの一覧から、合いそうなものを選ぶ。"""
    headers = {"Authorization": f"Bearer {key}", **(extra_headers or {})}
    async with session.get(f"{base_url}/models", headers=headers) as resp:
        data = await resp.json(content_type=None)
        if resp.status != 200:
            return None
    ids = [m.get("id", "") for m in data.get("data", []) if m.get("id")]
    return pick_model(ids)


# 会話に向かないモデル（音声・安全チェック・埋め込み など）
_NOT_CHAT = ("whisper", "tts", "guard", "embed", "playai", "orpheus", "compound", "distil", "vision", "audio")


def _prefer(ids, preferences):
    for word in preferences:
        for model_id in ids:
            if word in model_id.lower():
                return model_id
    return ids[0] if ids else None


def _pick_groq(ids):
    ids = [i for i in ids if not any(word in i.lower() for word in _NOT_CHAT)]
    return _prefer(ids, ("llama-4-maverick", "llama-4-scout", "llama-3.3-70b", "qwen", "kimi",
                         "gpt-oss-120b", "gpt-oss", "llama"))


def _pick_openrouter(ids):
    ids = [i for i in ids if i.endswith(":free") and not any(word in i.lower() for word in _NOT_CHAT)]
    return _prefer(ids, ("llama-3.3-70b", "llama-4", "gemma", "qwen", "mistral", "deepseek", "gpt-oss"))


async def _ask_groq(session, system, history):
    return await _ask_openai_style(
        session, "Groq", "https://api.groq.com/openai/v1", _key("GROQ_API_KEY"),
        _model("Groq", "GROQ_MODEL", "llama-3.3-70b-versatile"), system, history,
        pick_model=_pick_groq,
    )


async def _ask_mistral(session, system, history):
    return await _ask_openai_style(
        session, "Mistral", "https://api.mistral.ai/v1", _key("MISTRAL_API_KEY"),
        _model("Mistral", "MISTRAL_MODEL", "mistral-small-latest"), system, history,
    )


async def _ask_openrouter(session, system, history):
    return await _ask_openai_style(
        session, "OpenRouter", "https://openrouter.ai/api/v1", _key("OPENROUTER_API_KEY"),
        _model("OpenRouter", "OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"), system, history,
        {"X-Title": "Support Bot"}, pick_model=_pick_openrouter,
    )


# ---- Claude（最後の予備・有料） ----

CLAUDE_DEFAULT_MODEL = "claude-haiku-5-5"
CLAUDE_MAX_TOKENS = 4096          # 考える分もここに入るので、答えが切れないよう多めにとる
_claude_client = None


def _claude():
    global _claude_client
    if _claude_client is None:
        _claude_client = anthropic.AsyncAnthropic(api_key=_key("ANTHROPIC_API_KEY"), timeout=40.0, max_retries=1)
    return _claude_client


async def _ask_claude(session, system, history):
    model = (os.getenv("CLAUDE_MODEL") or "").strip() or CLAUDE_DEFAULT_MODEL
    try:
        response = await _claude().messages.create(
            model=model,
            max_tokens=CLAUDE_MAX_TOKENS,
            system=system,
            messages=[{"role": role, "content": text} for role, text in history],
            output_config={"effort": "low"},   # チケットの短い質問に答えるだけなので、考えすぎない（安く速く）
        )
    except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as error:
        raise _Unusable(str(error))
    except anthropic.BadRequestError as error:
        if "credit" in str(error).lower():   # クレジットが残っていない
            raise _Unusable(str(error))
        raise
    if response.stop_reason == "refusal":
        return ""
    return "".join(block.text for block in response.content if block.type == "text")


async def ask_ai(system, history):
    """history は [("user"|"assistant", 本文), ...]。答えられなければ None。"""
    async with aiohttp.ClientSession(timeout=TIMEOUT) as session:
        for name, ask in _providers():
            if time.time() < _disabled_until.get(name, 0):
                continue
            try:
                answer = (await ask(session, system, history) or "").strip()
                if answer:
                    return answer
                logger.warning("AI(%s)の返事が空でした。", name)
            except _Unusable as error:
                # キーの間違い・契約が必要 など。直るまでしばらく飛ばす
                _disabled_until[name] = time.time() + DISABLE_SECONDS
                logger.warning("AI(%s)はキーか契約の問題で使えません（%s分飛ばします）: %s",
                               name, DISABLE_SECONDS // 60, str(error)[:300])
            except Exception as error:  # 上限・通信エラー・モデルが無い などは次のAIへ
                logger.warning("AI(%s)で答えられませんでした: %s", name, str(error)[:300])
    return None
