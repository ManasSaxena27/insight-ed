"""Insight Ed: student-first technology research.

Every new brief costs exactly one Tavily basic search (1 credit) and one Groq
completion, the same as the original app. Identical repeat requests are served
from a local cache and cost nothing.
"""

import html
import json
import os
import re
import ssl
import time
import uuid
from datetime import datetime
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

import certifi
import streamlit as st
from groq import Groq

DEFAULT_MODEL_ID = "openai/gpt-oss-20b"
TAVILY_URL = "https://api.tavily.com/search"
MAX_SOURCES = 5            # Basic search costs 1 credit whatever this is (max 20)
EXCERPT_CHARS = 900        # Characters of each excerpt sent to Groq
MAX_COMPLETION_TOKENS = 2048
CACHE_TTL_SECONDS = 6 * 60 * 60
MAX_HISTORY = 20
PAGES = ["Home", "Get recommendations", "Research a product", "Compare products", "Saved briefs"]

st.set_page_config(page_title="Insight Ed", page_icon="✳", layout="wide", initial_sidebar_state="expanded")

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
:root{--ink:#142624;--muted:#687b75;--green:#176b5e;--mint:#e6f3ec;--line:#e5ece7;--canvas:#f7faf7;--gold:#dfb95c;--warn:#a2561b;--warnbg:#fbefe3}
.stApp{background:radial-gradient(ellipse at 95% 0%,#eef5ea 0,transparent 36%),var(--canvas);color:var(--ink);font-family:'DM Sans',sans-serif}
header[data-testid="stHeader"]{background:var(--canvas)!important;color:var(--ink)!important;border-bottom:1px solid var(--line)}
header[data-testid="stHeader"] button,header[data-testid="stHeader"] a{color:var(--muted)!important}
.block-container{max-width:1380px;padding-top:2rem;padding-bottom:4rem}
h1,h2,h3,h4{font-family:'Manrope',sans-serif!important;letter-spacing:-.04em;color:var(--ink)}
h1{font-size:clamp(2rem,4vw,3.25rem)!important;line-height:1.08!important}
[data-testid="stWidgetLabel"],[data-testid="stWidgetLabel"] p,[data-testid="stWidgetLabel"] label{color:#334d44!important;opacity:1!important}
[data-testid="stForm"] [data-testid="stMarkdownContainer"] p{color:#52675e}
[data-testid="stSidebar"]{background:#f1f5f0;border-right:1px solid var(--line)}
[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{color:#61736c}
.brand{font:800 1.8rem Manrope,sans-serif;letter-spacing:-.05em;color:#153b34;padding:6px 0 18px}
.brand span{color:var(--green)}
.hero{position:relative;overflow:hidden;background:linear-gradient(118deg,#e2f2e9 0%,#edf5e9 53%,#f6f0df 100%);border:1px solid #d8e8dc;border-radius:28px;padding:clamp(28px,5vw,58px);margin:6px 0 26px;box-shadow:0 16px 42px rgba(31,78,60,.07)}
.hero:after{content:'✳';position:absolute;right:6%;top:2%;font-size:clamp(9rem,18vw,16rem);line-height:1;color:#176b5e;opacity:.065;pointer-events:none}
.hero h1{font-size:clamp(2.5rem,5vw,4.3rem);line-height:1.02;max-width:760px;margin:12px 0 16px;position:relative;z-index:1}
.hero p{font-size:1.08rem;color:#536b62;max-width:650px;position:relative;z-index:1}
.eyebrow{font-size:.72rem;letter-spacing:.16em;text-transform:uppercase;color:#176b5e;font-weight:700}
.panel{background:rgba(255,255,255,.92);border:1px solid var(--line);border-radius:20px;padding:24px;height:100%;box-shadow:0 8px 24px rgba(24,54,43,.035);transition:transform .18s ease,box-shadow .18s ease}
.panel:hover{transform:translateY(-3px);box-shadow:0 14px 30px rgba(24,54,43,.08)}
.small{font-size:.88rem;color:var(--muted)}
.pill{display:inline-block;padding:6px 11px;border-radius:99px;background:#eaf4ee;color:#216253;font-size:.75rem;font-weight:700;margin:2px 5px 2px 0}
.trust{font-size:.84rem;color:#536860;background:#f0f6f1;padding:15px 18px;border-radius:14px;border:1px solid #e0ebe2}
div[data-testid="stButton"] button,div[data-testid="stFormSubmitButton"] button,div[data-testid="stDownloadButton"] button{background:#176b5e!important;color:#fff!important;border:1px solid #176b5e!important;border-radius:12px;font-weight:700;min-height:2.9rem;transition:all .16s ease}
div[data-testid="stButton"] button *,div[data-testid="stFormSubmitButton"] button *,div[data-testid="stDownloadButton"] button *{color:#fff!important;opacity:1!important}
div[data-testid="stButton"] button:hover,div[data-testid="stFormSubmitButton"] button:hover,div[data-testid="stDownloadButton"] button:hover{background:#12584d!important;border-color:#12584d!important;box-shadow:0 6px 18px rgba(23,107,94,.18)}
div[data-testid="stMetric"]{background:white;border:1px solid var(--line);padding:14px 17px;border-radius:16px;box-shadow:0 6px 18px rgba(24,54,43,.03)}
div[data-testid="stForm"]{background:rgba(255,255,255,.92);border:1px solid var(--line);padding:22px 24px 14px;border-radius:20px;box-shadow:0 8px 24px rgba(24,54,43,.035)}
.step-label{font-size:.72rem;letter-spacing:.12em;text-transform:uppercase;font-weight:700;color:var(--green)}
.card{background:#fff;border:1px solid var(--line);border-radius:18px;padding:20px 20px 16px;height:100%;box-shadow:0 8px 24px rgba(24,54,43,.04);margin-bottom:14px}
.card h4{margin:4px 0 8px;font-size:1.12rem;line-height:1.25}
.card .price{font:700 1.05rem Manrope,sans-serif;color:#153b34}
.card .fit{font-size:.9rem;color:#3d5850;margin:8px 0 10px}
.card ul{margin:4px 0 8px;padding-left:0;list-style:none}
.card li{font-size:.88rem;margin:3px 0;color:#2f4842}
.card li.good:before{content:'✓ ';color:var(--green);font-weight:700}
.card li.bad:before{content:'– ';color:var(--warn);font-weight:700}
.badge{display:inline-block;padding:3px 9px;border-radius:99px;font-size:.72rem;font-weight:700;margin-left:6px;vertical-align:middle}
.badge.ok{background:#e3f3ea;color:#176b5e}.badge.warn{background:var(--warnbg);color:var(--warn)}.badge.muted{background:#eef1ef;color:#687b75}
.srcs{font-size:.78rem;color:var(--muted);margin-top:6px}
.srcs a{color:#176b5e;text-decoration:none;font-weight:700;margin-right:6px}
.factor-table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:14px;overflow:hidden}
.factor-table th,.factor-table td{padding:10px 14px;border-bottom:1px solid var(--line);text-align:left;font-size:.9rem;vertical-align:top}
.factor-table th{background:#f0f6f1;font-size:.75rem;letter-spacing:.08em;text-transform:uppercase;color:#536860}
.source-row{padding:10px 0;border-bottom:1px solid var(--line)}
.source-row a{color:#176b5e;font-weight:700;text-decoration:none}
.card{position:relative;overflow:hidden;padding:0}
.card-body{padding:16px 20px 16px}
.photo{position:relative;background:linear-gradient(135deg,#eef5f0,#f7f3e6);display:flex;align-items:center;justify-content:center;overflow:hidden;border-bottom:1px solid var(--line)}
.photo.md{height:190px}.photo.lg{height:300px}.photo.sm{height:130px;border-radius:12px;border:1px solid var(--line)}
.photo .ph{font-size:3.2rem;opacity:.55}
.photo img{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;background:#fff;padding:10px}
.photo img:not([src]),.photo img[src='']{display:none}
.photo-note{position:absolute;bottom:8px;left:8px;background:rgba(20,38,36,.72);color:#fff;font-size:.68rem;padding:3px 8px;border-radius:99px}
.hero-card h4{font-size:1.4rem}
.ribbon{position:absolute;top:14px;left:14px;z-index:2;background:var(--gold);color:#3b2c06;font-weight:800;font-size:.78rem;padding:6px 12px;border-radius:99px;box-shadow:0 4px 12px rgba(0,0,0,.1)}
.mini{font-size:.7rem;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);font-weight:700;margin-top:8px}
.vs{display:flex;align-items:center;justify-content:center;height:300px;font:800 1.6rem Manrope,sans-serif;color:var(--green)}
.verdict{display:flex;gap:14px;align-items:flex-start;background:#fffaf0;border:1px solid #f0e2bd;border-radius:16px;padding:16px 18px;margin:6px 0 18px;color:#3d3a2c}
.verdict span{font-size:1.6rem}
.gallery{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}
.gallery figure{margin:0}.gallery figcaption{font-size:.74rem;color:var(--muted);margin-top:5px;line-height:1.3}
.fav{width:16px;height:16px;vertical-align:-3px;margin-right:6px;border-radius:3px}
@media(max-width:700px){.hero{border-radius:20px;padding:26px 22px}.hero:after{right:-10%;top:10%;font-size:9rem}.block-container{padding-top:1rem}}
hr{border-color:var(--line)}
</style>
""", unsafe_allow_html=True)


# --------------------------------------------------------------------------
# Small helpers
# --------------------------------------------------------------------------

def get_api_key(name):
    try:
        secret = st.secrets.get(name, "")
    except Exception:
        secret = ""
    return secret or os.getenv(name, "")


def esc(value):
    return html.escape(str(value or ""), quote=True)


def clean_text(value, limit=180):
    """Strip HTML, citation markers and markdown emphasis from model output."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        value = str(value)
    if not isinstance(value, str):
        return ""
    value = re.sub(r"<[^>]+>", " ", value)
    value = re.sub(r"\[\s*S?\d+(?:\s*[,;]\s*S?\d+)*\s*\]", "", value)
    value = re.sub(r"[*`]+", "", value)
    value = re.sub(r"\s+", " ", value).strip(" -–·")
    return value[:limit].rstrip()


def clean_list(value, max_items=5, limit=90):
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        return []
    out = []
    for entry in value:
        text = clean_text(entry, limit)
        if text and text.lower() not in (o.lower() for o in out):
            out.append(text)
    return out[:max_items]


def clean_source_ids(value, n_sources):
    if not isinstance(value, list):
        value = [value]
    ids = []
    for entry in value:
        match = re.search(r"\d+", str(entry))
        if match:
            num = int(match.group())
            if 1 <= num <= n_sources and num not in ids:
                ids.append(num)
    return ids


def is_unverified(text):
    return not text or "not verified" in text.lower()


def safe_url(url):
    return url if urlparse(url or "").scheme in ("http", "https") else ""


def domain_of(url):
    host = urlparse(url or "").netloc.lower()
    return host[4:] if host.startswith("www.") else host


def parse_json_object(text):
    if not text:
        return {}
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", text, re.S)
        if not match:
            return {}
        try:
            obj = json.loads(match.group(0))
        except json.JSONDecodeError:
            return {}
    return obj if isinstance(obj, dict) else {}


# --------------------------------------------------------------------------
# Price and budget checks (local, no API cost)
# --------------------------------------------------------------------------

CURRENCY_AMOUNT = re.compile(r"(?:₹|rs\.?|inr|\$|usd|£|gbp|€|eur)\s*(\d[\d,]*(?:\.\d+)?)\s*(k|lakh|lac|l)?\b", re.I)
ANY_AMOUNT = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(k|lakh|lac|l)?\b", re.I)


def _to_number(num_text, unit):
    num = float(num_text.replace(",", ""))
    unit = (unit or "").lower()
    if unit == "k":
        num *= 1_000
    elif unit in ("lakh", "lac", "l"):
        num *= 100_000
    return num


def parse_amounts(text):
    if not text:
        return []
    matches = list(CURRENCY_AMOUNT.finditer(text)) or list(ANY_AMOUNT.finditer(text))
    return [_to_number(m.group(1), m.group(2)) for m in matches]


def parse_budget_text(text):
    amounts = parse_amounts(text)
    if len(amounts) >= 2:
        return (min(amounts[:2]), max(amounts[:2]))
    if len(amounts) == 1:
        return (0.0, amounts[0])
    return None


def budget_status(price_text, budget):
    if not budget:
        return None
    if is_unverified(price_text):
        return ("Price not verified", "muted")
    amounts = parse_amounts(price_text)
    if not amounts:
        return ("Price not verified", "muted")
    price = amounts[0]
    low, high = budget
    if price > high:
        return ("Above your range", "warn")
    if price < low:
        return ("Below your range", "ok")
    return ("Within your range", "ok")


# --------------------------------------------------------------------------
# API layer: exactly 1 Tavily search + 1 Groq call per new brief
# --------------------------------------------------------------------------

class ResearchError(Exception):
    def __init__(self, message, provider="", rate_limited=False, detail=None, headers=None):
        super().__init__(message)
        self.provider = provider
        self.rate_limited = rate_limited
        self.detail = detail
        self.headers = headers or {}


SYSTEM_PROMPT = (
    "You are Insight Ed, a careful student technology researcher. Use only the supplied search excerpts, "
    "which are numbered S1, S2 and so on. Return one valid JSON object only. Use short phrases, ideally "
    "2-8 words per value. Never put markdown, HTML, citation markers or bracketed references inside text "
    "values; instead list supporting source numbers as integers in each item's sources array. Never invent "
    "prices, specifications, ratings, availability or sources. If a detail is unsupported, write Not verified."
)


IMAGE_SKIP = re.compile(r"logo|icon|favicon|sprite|avatar|badge|banner|placeholder|pixel|tracking|\.svg|\.gif", re.I)
STOPWORDS = {"the", "and", "for", "with", "inch", "gen", "new", "review", "best", "price", "india", "vs", "of", "in", "on", "a"}
MAX_IMAGES = 12


def _image_entry(item, source_id=None):
    if isinstance(item, str):
        url, description = item, ""
    elif isinstance(item, dict):
        url, description = item.get("url", ""), item.get("description", "") or ""
    else:
        return None
    url = safe_url(url)
    if not url or IMAGE_SKIP.search(url):
        return None
    return {"url": url, "description": clean_text(description, 160), "source": source_id}


def collect_images(data, sources):
    """Images from each source first (more likely to show that page's product), then query images."""
    images, seen = [], set()
    candidates = []
    for result, src in zip(data.get("results", [])[:MAX_SOURCES], sources):
        candidates += [_image_entry(img, src["id"]) for img in (result.get("images") or [])[:3]]
    candidates += [_image_entry(img) for img in (data.get("images") or [])]
    for img in candidates:
        if img and img["url"] not in seen:
            seen.add(img["url"])
            images.append(img)
    for i, img in enumerate(images[:MAX_IMAGES], start=1):
        img["id"] = i
    return images[:MAX_IMAGES]


def tavily_search(query, api_key):
    payload = {
        "query": query[:380],
        "search_depth": "basic",   # 1 credit; images do not change the depth-based cost
        "max_results": MAX_SOURCES,
        "include_answer": False,
        "include_raw_content": False,
        "include_images": True,
        "include_image_descriptions": True,
        "include_favicon": True,
        "include_usage": True,
    }
    request = Request(
        TAVILY_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        tls_context = ssl.create_default_context(cafile=certifi.where())
        with urlopen(request, timeout=25, context=tls_context) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        limited = exc.code in (429, 432, 433)
        if exc.code == 401:
            message = "Tavily rejected the API key (HTTP 401). Check TAVILY_API_KEY."
        elif limited:
            message = f"Tavily usage or rate limit reached (HTTP {exc.code})."
        else:
            message = f"Tavily search failed (HTTP {exc.code})."
        raise ResearchError(message, "Tavily", limited, detail, dict(exc.headers or {})) from exc
    except URLError as exc:
        raise ResearchError(f"Tavily network error: {exc.reason}", "Tavily") from exc

    sources = []
    for item in data.get("results", [])[:MAX_SOURCES]:
        sources.append({
            "id": len(sources) + 1,
            "title": clean_text(item.get("title", ""), 160) or "Source",
            "url": safe_url(item.get("url", "")),
            "content": re.sub(r"\s+", " ", item.get("content", "") or "").strip()[:EXCERPT_CHARS],
            "favicon": safe_url(item.get("favicon", "")),
        })
    images = collect_images(data, sources)
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    credits = usage.get("credits")
    return sources, images, credits if isinstance(credits, (int, float)) else 1


IMAGE_RULE = ('Also give each item an "image" field: the number of the image (I1, I2, ...) whose description '
              'clearly shows that exact product, as an integer, or 0 if none clearly matches. Never guess.')


def groq_summarize(prompt, sources, images, api_key, model_id):
    source_context = "\n\n".join(
        f"[S{s['id']}] {s['title']}\nURL: {s['url']}\nExcerpt: {s['content']}" for s in sources
    )
    if images:
        image_lines = "\n".join(
            f"[I{img['id']}] {img['description'] or 'no description'}"
            + (f" (from S{img['source']})" if img["source"] else "")
            for img in images
        )
        prompt = f"{prompt}\n{IMAGE_RULE}\n\nImages found:\n{image_lines}"
    # max_retries=0: never spend extra quota silently on automatic retries.
    client = Groq(api_key=api_key, max_retries=0, timeout=60)
    try:
        response = client.chat.completions.create(
            model=model_id,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": f"{prompt}\n\nSearch results to analyze:\n{source_context}"},
            ],
            temperature=0.3,
            max_completion_tokens=MAX_COMPLETION_TOKENS,
            response_format={"type": "json_object"},
            top_p=1,
            reasoning_effort="low",
            stream=False,
        )
        return parse_json_object(response.choices[0].message.content or "")
    except Exception as exc:
        status = getattr(exc, "status_code", None)
        body = getattr(exc, "body", None)
        api_error = body.get("error", body) if isinstance(body, dict) else None
        # gpt-oss sometimes fails strict JSON validation; Groq returns the draft,
        # so try to salvage it instead of paying for a second call.
        if isinstance(api_error, dict) and api_error.get("failed_generation"):
            salvaged = parse_json_object(api_error["failed_generation"])
            if salvaged:
                return salvaged
        detail = None
        if isinstance(api_error, dict):
            detail = api_error.get("message") or api_error.get("code")
        response_obj = getattr(exc, "response", None)
        headers = dict(getattr(response_obj, "headers", {}) or {}) if response_obj is not None else {}
        text = str(exc)
        limited = status == 429 or "rate_limit" in text.lower()
        message = "Groq usage or rate limit reached." if limited else f"Groq request failed: {detail or text[:300]}"
        raise ResearchError(message, "Groq", limited, detail, headers) from exc


@st.cache_data(ttl=CACHE_TTL_SECONDS, max_entries=64, show_spinner=False)
def cached_research(prompt, query, model_id, nonce):
    """One search + one summary. Cached so identical repeats cost nothing.

    The nonce only exists to bypass the cache when the user asks for fresh results.
    """
    tavily_key = get_api_key("TAVILY_API_KEY")
    groq_key = get_api_key("GROQ_API_KEY")
    sources, images, credits = tavily_search(query, tavily_key)
    if not sources:
        raise ResearchError("Search did not return any source pages. Try a more specific product name.", "Tavily")
    raw = groq_summarize(prompt, sources, images, groq_key, model_id)
    return {"raw": raw, "sources": sources, "images": images, "credits": credits, "fetched_at": time.time()}


def show_research_error(err):
    if err.rate_limited:
        st.error(f"{err.provider} rejected the request because its rate or usage limit was reached.")
        st.markdown("Check [Tavily usage](https://app.tavily.com) for search credits and "
                    "[Groq limits](https://console.groq.com/settings/limits) for model tokens.")
    else:
        st.error(str(err))
    if err.detail:
        st.caption(f"{err.provider} detail: {err.detail}")
    names = {
        "x-ratelimit-remaining-requests": "Remaining requests",
        "x-ratelimit-remaining-tokens": "Remaining tokens",
        "x-ratelimit-reset-requests": "Request reset",
        "x-ratelimit-reset-tokens": "Token reset",
        "retry-after": "Retry after",
    }
    lowered = {k.lower(): v for k, v in err.headers.items()}
    shown = [f"{label}: {lowered[key]}" for key, label in names.items() if lowered.get(key)]
    if shown:
        st.caption(" · ".join(shown))
    st.caption("No automatic retry was made, to avoid using more of your quota.")


def run_research(prompt, query):
    missing = [name for name in ("TAVILY_API_KEY", "GROQ_API_KEY") if not get_api_key(name)]
    if missing:
        st.error("Add the missing API key(s) to `.streamlit/secrets.toml`: " + ", ".join(missing))
        st.code('TAVILY_API_KEY = "your-tavily-key"\nGROQ_API_KEY = "your-groq-key"', language="toml")
        st.markdown("Create a search key at [Tavily](https://app.tavily.com) and a model key at "
                    "[Groq Console](https://console.groq.com/keys). Keep both private.")
        return None
    model_id = get_api_key("GROQ_MODEL") or DEFAULT_MODEL_ID
    nonce = "" if st.session_state.get("reuse_cache", True) else uuid.uuid4().hex
    started = time.time()
    with st.status("Finding the best evidence for you…", expanded=False) as status:
        status.write("Searching the web and collecting product photos")
        try:
            payload = cached_research(prompt, query, model_id, nonce)
        except ResearchError as err:
            status.update(label="Something went wrong", state="error")
            show_research_error(err)
            return None
        except Exception as exc:  # unexpected failure: report it plainly
            status.update(label="Something went wrong", state="error")
            st.error(f"Research request failed: {exc}")
            return None
        status.write(f"Read {len(payload['sources'])} sources and wrote your brief")
        status.update(label="Your brief is ready", state="complete")
    reused = payload["fetched_at"] < started
    if not reused:
        usage = st.session_state.setdefault("usage", {"searches": 0, "summaries": 0})
        usage["searches"] += payload.get("credits", 1)
        usage["summaries"] += 1
    return {"raw": payload["raw"], "sources": payload["sources"], "images": payload.get("images", []),
            "reused": reused, "query": query}


# --------------------------------------------------------------------------
# Normalising model output
# --------------------------------------------------------------------------

def normalize_result(raw, n_sources):
    items = []
    for entry in raw.get("items", []) if isinstance(raw.get("items"), list) else []:
        if not isinstance(entry, dict):
            continue
        product = clean_text(entry.get("product"), 120)
        if not product:
            continue
        items.append({
            "product": product,
            "price": clean_text(entry.get("price"), 70) or "Not verified",
            "fit": clean_text(entry.get("fit"), 140),
            "strengths": clean_list(entry.get("strengths")),
            "tradeoffs": clean_list(entry.get("tradeoffs")),
            "sources": clean_source_ids(entry.get("sources", []), n_sources),
            "image_choice": entry.get("image", 0),
        })
    themes = raw.get("review_themes") if isinstance(raw.get("review_themes"), dict) else {}
    factors = []
    for entry in raw.get("factors", []) if isinstance(raw.get("factors"), list) else []:
        if isinstance(entry, dict) and clean_text(entry.get("factor")):
            edge = clean_text(entry.get("edge"), 20)
            edge = edge if edge in ("A", "B", "Tie") else "Not verified"
            factors.append({"factor": clean_text(entry.get("factor"), 60), "edge": edge,
                            "note": clean_text(entry.get("note"), 140)})
    return {
        "items": items[:5],
        "summary": clean_text(raw.get("summary"), 420),
        "verify": clean_list(raw.get("verify_before_buying"), 5, 110),
        "praised": clean_list(themes.get("praised"), 5),
        "criticized": clean_list(themes.get("criticized"), 5),
        "factors": factors[:8],
        "choose_a_if": clean_text(raw.get("choose_a_if"), 200),
        "choose_b_if": clean_text(raw.get("choose_b_if"), 200),
    }


def evidence_level(result, n_sources):
    items = result["items"]
    if not items:
        return "Limited"
    cited = {sid for item in items for sid in item["sources"]}
    verified_prices = sum(not is_unverified(item["price"]) for item in items)
    if len(cited) >= 3 and verified_prices >= max(1, len(items) // 2):
        return "Strong"
    if len(cited) >= 2 or verified_prices >= 1:
        return "Moderate"
    return "Limited"


def _tokens(text):
    return {t for t in re.findall(r"[a-z0-9]+", (text or "").lower()) if len(t) > 1 and t not in STOPWORDS}


def _match_score(product, image):
    wanted = _tokens(product)
    if not wanted:
        return 0.0
    found = _tokens(image["description"] + " " + image["url"].replace("-", " ").replace("_", " "))
    overlap = wanted & found
    if len(wanted) > 1 and len(overlap) < 2:
        return 0.0
    return len(overlap) / len(wanted)


def assign_images(items, images, single_product=False):
    """Pick a photo per item: model's choice first, then name matching, then the item's own source."""
    by_id = {img["id"]: img for img in images}
    used = set()
    for item in items:
        item["image"], item["image_note"] = "", ""
        choice = clean_source_ids([item.pop("image_choice", 0)], len(images))
        candidate = by_id.get(choice[0]) if choice else None
        if not candidate or candidate["url"] in used:
            scored = sorted(((_match_score(item["product"], img), img) for img in images if img["url"] not in used),
                            key=lambda pair: pair[0], reverse=True)
            candidate = scored[0][1] if scored and scored[0][0] >= 0.5 else None
        if not candidate:
            own = [img for img in images if img["source"] in item["sources"] and img["url"] not in used]
            if own:
                candidate = own[0]
                item["image_note"] = "Photo from a supporting source"
        if candidate:
            item["image"] = candidate["url"]
            used.add(candidate["url"])
    if single_product and items and not items[0]["image"] and images:
        items[0]["image"] = images[0]["url"]
        items[0]["image_note"] = "Related image from search"


def fallback_items(sources):
    """Keep the shortlist useful when the model cannot verify anything."""
    items = []
    for source in sources[:3]:
        items.append({
            "product": source["title"][:100],
            "price": "Price not verified",
            "fit": "Potential option · check price",
            "strengths": ["Relevant search result"],
            "tradeoffs": ["Exact model and price need checking"],
            "sources": [source["id"]],
        })
    return items


CATEGORY_ICONS = {"Laptop": "💻", "Tablet": "📲", "AI study assistant": "🤖", "Phone": "📱",
                  "Headphones": "🎧", "Other technology": "🔌"}


ICON_HINTS = [
    (r"laptop|macbook|ideapad|thinkpad|vivobook|zenbook|pavilion|inspiron|chromebook|notebook", "💻"),
    (r"ipad|tablet|galaxy tab|\btab\b|surface", "📲"),
    (r"iphone|pixel|phone|galaxy s|oneplus|redmi|nothing", "📱"),
    (r"gpt|claude|gemini|copilot|perplexity|notion|grammarly|subscription|\bplus\b|\bpro\b", "🤖"),
    (r"headphone|earbud|buds|airpods|wh-|sony xm", "🎧"),
]


def guess_icon(name):
    for pattern, icon in ICON_HINTS:
        if re.search(pattern, name.lower()):
            return icon
    return "✳"


def apply_example(target):
    """Fill form fields from a one-click example chip."""
    choice = st.session_state.get(f"{target}_examples")
    example = EXAMPLES[target].get(choice)
    if example:
        st.session_state.update(example)
    st.session_state[f"{target}_examples"] = None


EXAMPLES = {
    "rp": {
        "💻 Coding laptop": {"rp_product": "Lenovo IdeaPad Slim 5 14 inch", "rp_use": "CSE, programming and AI/ML coursework", "rp_budget": "₹55,000–₹70,000"},
        "📲 Note-taking tablet": {"rp_product": "iPad Air M3", "rp_use": "handwritten notes and online classes", "rp_budget": "₹55,000–₹65,000"},
        "🤖 AI study assistant": {"rp_product": "ChatGPT Plus", "rp_use": "coding explanations and research", "rp_budget": "₹0–₹2,000 per month"},
    },
    "cp": {
        "🤖 ChatGPT Plus vs Claude Pro": {"cp_a": "ChatGPT Plus", "cp_b": "Claude Pro", "cp_use": "CSE student using AI for coding and research", "cp_budget": "₹1,500–₹2,000/month"},
        "💻 MacBook Air M3 vs ThinkPad E14": {"cp_a": "MacBook Air M3", "cp_b": "Lenovo ThinkPad E14", "cp_use": "programming, long battery for classes", "cp_budget": "₹70,000–₹1,10,000"},
        "📲 iPad Air vs Galaxy Tab S9 FE": {"cp_a": "iPad Air M3", "cp_b": "Samsung Galaxy Tab S9 FE", "cp_use": "note-taking and reading PDFs", "cp_budget": "₹35,000–₹65,000"},
    },
}


def save_brief(kind, title, research, budget=None, allow_fallback=False, labels=None, icon="✳"):
    result = normalize_result(research["raw"], len(research["sources"]))
    if not result["items"] and allow_fallback:
        result["items"] = fallback_items(research["sources"])
        result["summary"] = ("Potential options found. Exact models and current prices need checking; "
                             "they are not confirmed within your range yet.")
    images = research.get("images", [])
    assign_images(result["items"], images, single_product=(kind == "Research"))
    entry = {
        "images": images,
        "icon": icon,
        "id": uuid.uuid4().hex[:10],
        "kind": kind,
        "title": title,
        "created": datetime.now().strftime("%d %b %Y, %H:%M"),
        "result": result,
        "sources": research["sources"],
        "budget": budget,
        "labels": labels,
        "reused": research["reused"],
        "query": research["query"],
    }
    history = st.session_state.setdefault("history", [])
    history.insert(0, entry)
    del history[MAX_HISTORY:]
    return entry


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

def source_links(ids, sources):
    by_id = {s["id"]: s for s in sources}
    links = []
    for sid in ids:
        src = by_id.get(sid)
        if src and src["url"]:
            links.append(f"<a href='{esc(src['url'])}' target='_blank' rel='noopener' title='{esc(src['title'])}'>"
                         f"{esc(domain_of(src['url']) or 'S' + str(sid))}</a>")
    return "<div class='srcs'>📎 Based on " + " ".join(links) + "</div>" if links else \
        "<div class='srcs'>📎 Not linked to a specific source</div>"


def photo_html(item, icon, size="md"):
    """Photo sits over an icon placeholder: if the image fails to load (alt=''), the icon shows instead."""
    img = ""
    if item.get("image"):
        img = (f"<img src='{esc(item['image'])}' alt='' loading='lazy' referrerpolicy='no-referrer' "
               f"title='{esc(item['product'])}'>")
    note = f"<div class='photo-note'>{esc(item['image_note'])}</div>" if item.get("image_note") else ""
    return f"<div class='photo {size}'><span class='ph'>{esc(icon)}</span>{img}{note}</div>"


def item_card_html(item, sources, budget, icon, label=None, ribbon=None, size="md"):
    parts = [f"<div class='card{' hero-card' if size == 'lg' else ''}'>"]
    if ribbon:
        parts.append(f"<div class='ribbon'>{esc(ribbon)}</div>")
    parts.append(photo_html(item, icon, size))
    parts.append("<div class='card-body'>")
    if label:
        parts.append(f"<div class='step-label'>{esc(label)}</div>")
    parts.append(f"<h4>{esc(item['product'])}</h4>")
    status = budget_status(item["price"], budget)
    badge = f"<span class='badge {status[1]}'>{esc(status[0])}</span>" if status else ""
    parts.append(f"<div class='price'>{esc(item['price'])}{badge}</div>")
    if item["fit"]:
        parts.append(f"<div class='fit'><b>Why it suits you:</b> {esc(item['fit'])}</div>")
    if item["strengths"]:
        parts.append("<div class='mini'>What's good</div><ul>"
                     + "".join(f"<li class='good'>{esc(s)}</li>" for s in item["strengths"]) + "</ul>")
    if item["tradeoffs"]:
        parts.append("<div class='mini'>Watch out for</div><ul>"
                     + "".join(f"<li class='bad'>{esc(t)}</li>" for t in item["tradeoffs"]) + "</ul>")
    parts.append(source_links(item["sources"], sources))
    parts.append("</div></div>")
    return "".join(parts)


def brief_to_markdown(entry):
    r = entry["result"]
    lines = [f"# Insight Ed · {entry['kind']}: {entry['title']}", f"_Generated {entry['created']}_", ""]
    if r["summary"]:
        lines += [f"**Takeaway:** {r['summary']}", ""]
    labels = entry.get("labels") or []
    for i, item in enumerate(r["items"]):
        prefix = f"{labels[i]}: " if i < len(labels) else ""
        lines.append(f"## {prefix}{item['product']}")
        if item.get("image"):
            lines.append(f"![{item['product']}]({item['image']})")
        lines.append(f"- Price: {item['price']}")
        status = budget_status(item["price"], entry.get("budget"))
        if status:
            lines.append(f"- Budget check: {status[0]}")
        if item["fit"]:
            lines.append(f"- Fit: {item['fit']}")
        if item["strengths"]:
            lines.append(f"- Strengths: {'; '.join(item['strengths'])}")
        if item["tradeoffs"]:
            lines.append(f"- Trade-offs: {'; '.join(item['tradeoffs'])}")
        if item["sources"]:
            lines.append(f"- Evidence: {', '.join('S' + str(s) for s in item['sources'])}")
        lines.append("")
    if r["praised"] or r["criticized"]:
        lines += ["## Review themes", f"- Praised: {'; '.join(r['praised']) or 'Not verified'}",
                  f"- Criticised: {'; '.join(r['criticized']) or 'Not verified'}", ""]
    if r["factors"]:
        lines += ["## Factor by factor", "| Factor | Edge | Note |", "|---|---|---|"]
        lines += [f"| {f['factor']} | {f['edge']} | {f['note']} |" for f in r["factors"]]
        lines.append("")
    if r["choose_a_if"] or r["choose_b_if"]:
        lines += [f"**Choose A if:** {r['choose_a_if']}", "", f"**Choose B if:** {r['choose_b_if']}", ""]
    if r["verify"]:
        lines += ["## Check before buying"] + [f"- [ ] {v}" for v in r["verify"]] + [""]
    lines.append("## Sources")
    lines += [f"- S{s['id']}: [{s['title']}]({s['url']})" for s in entry["sources"]]
    lines += ["", "_Summaries come from public web excerpts and can be incomplete. Confirm the exact model, "
                  "configuration, current price and availability before buying._"]
    return "\n".join(lines)


def render_cards(entry, items, start_index=0, per_row=3):
    labels = entry.get("labels") or []
    for start in range(0, len(items), per_row):
        row = items[start:start + per_row]
        cols = st.columns(per_row)
        for offset, item in enumerate(row):
            idx = start_index + start + offset
            label = labels[idx] if idx < len(labels) else None
            cols[offset].markdown(item_card_html(item, entry["sources"], entry.get("budget"), entry.get("icon", "✳"), label),
                                  unsafe_allow_html=True)


def render_gallery(entry, skip_urls):
    photos = [img for img in entry.get("images", []) if img["url"] not in skip_urls][:6]
    if not photos:
        return
    st.markdown("#### More photos from your sources")
    tiles = "".join(
        f"<figure><div class='photo sm'><span class='ph'>{esc(entry.get('icon', '✳'))}</span>"
        f"<img src='{esc(img['url'])}' alt='' loading='lazy' referrerpolicy='no-referrer'></div>"
        f"<figcaption>{esc(img['description'][:70] or 'Search image')}</figcaption></figure>"
        for img in photos
    )
    st.markdown(f"<div class='gallery'>{tiles}</div>", unsafe_allow_html=True)
    st.caption("Photos come from web search and may show a different colour or configuration.")


def render_brief(entry):
    r = entry["result"]
    sources = entry["sources"]
    items = r["items"]
    icon = entry.get("icon", "✳")
    st.markdown(f"<div class='eyebrow'>Your research brief · {esc(entry['kind'])}</div>", unsafe_allow_html=True)
    st.subheader(entry["title"])

    if r["summary"]:
        st.markdown(f"<div class='verdict'><span>💡</span><div><b>In short</b><br>{esc(r['summary'])}</div></div>",
                    unsafe_allow_html=True)

    if not items:
        st.info("No concise results were returned. Try a more specific product name or search again.")
    elif entry["kind"] == "Comparison":
        cols = st.columns([1, 0.12, 1])
        labels = entry.get("labels") or ["Option A", "Option B"]
        for col, item, label in ((cols[0], items[0], labels[0]), (cols[2], items[1] if len(items) > 1 else None, labels[1])):
            if item:
                col.markdown(item_card_html(item, sources, entry.get("budget"), icon, label, size="lg"), unsafe_allow_html=True)
        cols[1].markdown("<div class='vs'>VS</div>", unsafe_allow_html=True)
    elif entry["kind"] == "Research":
        render_cards(entry, items[:1], per_row=1) if len(items) == 1 else render_cards(entry, items)
    else:
        top, rest = items[0], items[1:]
        st.markdown(item_card_html(top, sources, entry.get("budget"), icon, ribbon="⭐ Top pick for you", size="lg"),
                    unsafe_allow_html=True)
        if rest:
            st.markdown("#### Other good options")
            render_cards(entry, rest, start_index=1, per_row=min(3, len(rest)) or 1)

    if r["factors"]:
        st.markdown("#### Factor by factor")
        a_name = items[0]["product"] if items else "A"
        b_name = items[1]["product"] if len(items) > 1 else "B"
        edge_text = {"A": f"🏆 {a_name}", "B": f"🏆 {b_name}", "Tie": "🤝 Tie", "Not verified": "❔ Not verified"}
        rows = "".join(
            f"<tr><td><b>{esc(f['factor'])}</b></td><td>{esc(edge_text[f['edge']])}</td><td>{esc(f['note'])}</td></tr>"
            for f in r["factors"]
        )
        st.markdown(f"<table class='factor-table'><tr><th>Factor</th><th>Better choice</th><th>Why</th></tr>{rows}</table>",
                    unsafe_allow_html=True)
        st.write("")

    if r["choose_a_if"] or r["choose_b_if"]:
        a, b = st.columns(2)
        a_name = items[0]["product"] if items else "A"
        b_name = items[1]["product"] if len(items) > 1 else "B"
        a.success(f"**Pick {a_name} if** {r['choose_a_if'] or 'Not verified'}")
        b.success(f"**Pick {b_name} if** {r['choose_b_if'] or 'Not verified'}")

    if r["praised"] or r["criticized"]:
        st.markdown("#### What reviewers say")
        p, c = st.columns(2)
        p.markdown("**👍 People like**\n" + "\n".join(f"- {x}" for x in r["praised"] or ["Not verified"]))
        c.markdown("**👎 People complain about**\n" + "\n".join(f"- {x}" for x in r["criticized"] or ["Not verified"]))

    if entry["kind"] == "Research":
        render_gallery(entry, {i["image"] for i in items if i.get("image")})

    if r["verify"]:
        st.markdown("#### ✅ Before you pay, check")
        for i, check in enumerate(r["verify"]):
            st.checkbox(check, key=f"verify_{entry['id']}_{i}")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Sources read", len(sources))
    m2.metric("Evidence", evidence_level(r, len(sources)))
    m3.metric("Prices found", f"{sum(not is_unverified(i['price']) for i in items)}/{len(items)}")
    m4.metric("API use", "Reused · 0" if entry["reused"] else "1 search + 1 AI")

    with st.expander(f"See all {len(sources)} sources", expanded=False):
        for s in sources:
            fav = f"<img class='fav' src='{esc(s['favicon'])}' alt=''>" if s.get("favicon") else "🌐 "
            link = f"<a href='{esc(s['url'])}' target='_blank' rel='noopener'>{esc(s['title'])}</a>" if s["url"] else esc(s["title"])
            st.markdown(
                f"<div class='source-row'>{fav}{link} <span class='small'>· {esc(domain_of(s['url']))}</span>"
                f"<div class='small'>{esc(s['content'][:240])}…</div></div>",
                unsafe_allow_html=True,
            )
        st.caption(f"Search query: {entry['query']}")

    st.download_button(
        "Download this brief",
        data=brief_to_markdown(entry),
        file_name=f"insight-ed-{re.sub(r'[^a-z0-9]+', '-', entry['title'].lower()).strip('-')[:40] or 'brief'}.md",
        mime="text/markdown",
        key=f"download_{entry['id']}",
        width="stretch",
    )



def find_entry(entry_id):
    for entry in st.session_state.get("history", []):
        if entry["id"] == entry_id:
            return entry
    return None


def show_last(page_key):
    entry = find_entry(st.session_state.get(f"last_{page_key}"))
    if entry:
        st.write("")
        render_brief(entry)


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------

with st.sidebar:
    st.markdown("<div class='brand'>✳ insight <span>ed</span></div>", unsafe_allow_html=True)
    st.caption("Student technology, with more context.")
    page = st.radio("Workspace", PAGES, key="workspace_page")
    st.caption(("✓" if get_api_key("TAVILY_API_KEY") else "○") + "  Tavily web search")
    st.caption(("✓" if get_api_key("GROQ_API_KEY") else "○") + "  Groq summaries")
    st.toggle("Reuse identical searches", value=True, key="reuse_cache",
              help="Repeating the exact same request within 6 hours shows the saved result and uses no credits.")
    usage = st.session_state.get("usage", {"searches": 0, "summaries": 0})
    st.caption(f"This session: {usage['searches']} Tavily credit(s) · {usage['summaries']} Groq call(s)")
    st.markdown("<div class='small'>Designed for thoughtful student choices · SDG 4</div>", unsafe_allow_html=True)

YEAR = datetime.now().year


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------

if page == "Home":
    st.markdown("<div class='hero'><div class='eyebrow'>Your student technology research desk</div><h1>Find tech that fits<br>your learning.</h1><p>Bring a product, a budget, or two options. Get current web evidence, clear trade-offs, and a recommendation shaped around how you study.</p><span class='pill'>Live web sources</span><span class='pill'>Evidence linked to every pick</span><span class='pill'>Your budget range</span></div>", unsafe_allow_html=True)
    st.markdown("### Start with a decision")
    cols = st.columns(3)
    cards = [
        ("01 · MATCH", "Get recommendations", "Find options for your budget, course, and priorities.", "Budget check"),
        ("02 · RESEARCH", "Research a product", "Check strengths, trade-offs, review themes, and student fit.", "Product brief"),
        ("03 · COMPARE", "Compare products", "See a factor-by-factor view of two choices.", "Side-by-side"),
    ]
    for col, (num, title, copy, chip) in zip(cols, cards):
        with col:
            st.markdown(f"<div class='panel'><div class='step-label'>{num}</div><h3 style='margin:14px 0 9px'>{title}</h3><div class='small'>{copy}</div><div style='margin-top:18px'><span class='pill'>{chip}</span></div></div>", unsafe_allow_html=True)
            st.button(f"Open {title.lower()} →", key=f"home_{title}", width="stretch",
                      on_click=lambda value=title: st.session_state.update(workspace_page=value))
    history = st.session_state.get("history", [])
    if history:
        st.markdown("### Pick up where you left off")
        recent_cols = st.columns(3)
        for col, entry in zip(recent_cols, history[:3]):
            top = entry["result"]["items"][0] if entry["result"]["items"] else {"product": entry["title"], "image": ""}
            with col:
                st.markdown(
                    f"<div class='card'>{photo_html(top, entry.get('icon', '✳'), 'md')}<div class='card-body'>"
                    f"<span class='pill'>{esc(entry['kind'])}</span><h4>{esc(entry['title'])}</h4>"
                    f"<div class='small'>{esc(entry['created'])}</div></div></div>",
                    unsafe_allow_html=True,
                )
        st.button("See all saved briefs →", key="home_saved",
                  on_click=lambda: st.session_state.update(workspace_page="Saved briefs"))
    st.write("")
    left, right = st.columns([1.35, 1])
    with left:
        st.markdown("### Designed for thoughtful choices")
        st.markdown("<div class='small'>A star rating can’t tell you whether a laptop lasts through a full day of classes or whether a study assistant handles your coding workflow. Insight Ed brings the evidence closer to your own needs, and shows which source backs each claim.</div>", unsafe_allow_html=True)
    with right:
        st.markdown("<div class='trust'><b>Evidence, with context</b><br>Each brief uses one web search and one AI summary. Web results are summarized, not treated as a complete review database. Open the linked sources and confirm today’s price and exact model before you buy.</div>", unsafe_allow_html=True)

elif page == "Research a product":
    st.markdown("<div class='eyebrow'>Product research · live web search</div>", unsafe_allow_html=True)
    st.title("What are you considering?")
    st.write("Type the product you're eyeing. You'll see what it looks like, what students like and dislike about it, and what to check before you pay.")
    st.pills("Not sure where to start? Try one:", list(EXAMPLES["rp"]), key="rp_examples",
             on_change=apply_example, args=("rp",))
    with st.form("product_research"):
        product = st.text_input("Product name", key="rp_product", placeholder="e.g. Lenovo IdeaPad Slim 5 14-inch, ChatGPT Plus, iPad Air M3")
        c1, c2 = st.columns(2)
        use = c1.text_input("Your course or use", key="rp_use", placeholder="e.g. CSE, coding, AI/ML coursework")
        budget_text = c2.text_input("Comfortable budget range (optional)", key="rp_budget", placeholder="e.g. ₹50,000–₹65,000 / ₹0–₹2,000 per month")
        submitted = st.form_submit_button("Search and analyze", type="primary", width="stretch")
    if submitted:
        if not product.strip():
            st.warning("Enter a product name first.")
        else:
            name = product.strip()
            prompt = f"""Research {name} for a student. Context: {use.strip() or 'general student use'}. Budget: {budget_text.strip() or 'not specified'}.
Return JSON exactly shaped like {{"items":[{{"product":"name and model","price":"actual observed price only","fit":"short student-fit phrase","strengths":["short keyword"],"tradeoffs":["short phrase"],"sources":[1]}}],"review_themes":{{"praised":["short phrase"],"criticized":["short phrase"]}},"verify_before_buying":["short check"],"summary":"short conditional takeaway"}}.
Usually return one item; return up to three only if the excerpts clearly cover distinct variants or configurations. If a budget was supplied, do not repeat it; report only the observed price. review_themes should reflect what reviewers in the excerpts actually say. verify_before_buying lists 2-4 things the student should confirm (e.g. exact RAM, warranty, regional price). Use Not verified where evidence is missing."""
            query = f"{name} review {use.strip()} students battery performance price {YEAR}"
            with st.spinner("Searching current sources and preparing your brief…"):
                research = run_research(prompt, query)
            if research:
                entry = save_brief("Research", name, research, budget=parse_budget_text(budget_text), icon=guess_icon(name))
                st.session_state["last_research"] = entry["id"]
    show_last("research")

elif page == "Get recommendations":
    st.markdown("<div class='eyebrow'>Student-fit shortlist · live web search</div>", unsafe_allow_html=True)
    st.title("What fits your study life?")
    st.write("Tell us your budget and how you study. You'll get a top pick with photos, a few alternatives, and a clear note on whether each price fits your range.")
    markets = {
        "India · INR (₹)": ("India", "₹"),
        "United States · USD ($)": ("US", "$"),
        "United Kingdom · GBP (£)": ("UK", "£"),
        "Other / global": ("", ""),
    }
    with st.form("recommendations"):
        c1, c2 = st.columns(2)
        category = c1.selectbox("What are you shopping for?", ["Laptop", "Tablet", "AI study assistant", "Phone", "Headphones", "Other technology"])
        market = c2.selectbox("Market", list(markets))
        r1, r2 = st.columns(2)
        low = r1.number_input("Minimum comfortable price", min_value=0, value=30000, step=1000)
        high = r2.number_input("Maximum comfortable price", min_value=0, value=65000, step=1000)
        course = st.text_input("Course or learning context", placeholder="e.g. CSE undergraduate")
        workload = st.text_input("Main workload", placeholder="e.g. programming, AI/ML coursework, research, online classes")
        priorities = st.multiselect("Top priorities", ["Long battery life", "Programming performance", "AI/ML capability", "Lightweight", "Good display", "Best value", "Long-term reliability", "Accessibility"], default=["Long battery life", "Programming performance"])
        submitted = st.form_submit_button("Find researched options", type="primary", width="stretch")
    if submitted:
        if high < low:
            st.error("The maximum price should be at least the minimum price.")
        else:
            region, symbol = markets[market]
            priority_text = ", ".join(priorities) or "balanced overall value"
            prompt = f"""Find {category} options for a student in market {market}. Budget {symbol}{low}-{symbol}{high}. Course: {course or 'student'}. Workload: {workload or 'general study'}. Priorities: {priority_text}.
Return JSON exactly shaped like {{"items":[{{"product":"name and model","price":"observed price or Price not verified","fit":"short fit phrase tied to the priorities","strengths":["short keyword"],"tradeoffs":["short phrase"],"sources":[1]}}],"verify_before_buying":["short check"],"summary":"short conditional takeaway"}}.
Give 3-5 relevant options from the excerpts, best match first. Do not exclude a relevant option just because its price is missing: write Price not verified. Report prices in the market currency exactly as observed; never convert currencies. Only call a product within budget when a source supports its price. Never repeat the student's budget range in a product field. verify_before_buying lists 2-4 checks such as exact configuration or current sale price."""
            top = " ".join(priorities[:2])
            query = f"best {category} for {course or 'students'} {workload} under {symbol}{high} {region} {top} {YEAR}"
            with st.spinner("Searching current options in your price range…"):
                research = run_research(prompt, query)
            if research:
                budget = (float(low), float(high)) if symbol else None
                title = f"{category} · {symbol}{low:,}–{symbol}{high:,}"
                entry = save_brief("Recommendations", title, research, budget=budget, allow_fallback=True,
                                   icon=CATEGORY_ICONS.get(category, "✳"))
                st.session_state["last_recommend"] = entry["id"]
    show_last("recommend")

elif page == "Compare products":
    st.markdown("<div class='eyebrow'>Side-by-side · your priorities first</div>", unsafe_allow_html=True)
    st.title("Compare two options")
    st.write("Enter any two products and choose the student needs that matter most. Research is generated for these products, not a fixed catalog.")
    st.pills("Popular comparisons:", list(EXAMPLES["cp"]), key="cp_examples",
             on_change=apply_example, args=("cp",))
    with st.form("comparison"):
        c1, c2 = st.columns(2)
        first = c1.text_input("Product A", key="cp_a", placeholder="e.g. ChatGPT Plus")
        second = c2.text_input("Product B", key="cp_b", placeholder="e.g. Claude Pro")
        student_context = st.text_input("Your course and intended use", key="cp_use", placeholder="e.g. CSE student using AI for coding explanations and research")
        budget_text = st.text_input("Your comfortable budget range (optional)", key="cp_budget", placeholder="e.g. ₹1,500–₹2,000/month")
        lens = st.multiselect("Factors to emphasize", ["Price and value", "Study and research usefulness", "Programming support", "Battery / portability (devices)", "Privacy and limitations", "Accessibility", "Build quality / reliability"], default=["Price and value", "Study and research usefulness"])
        submitted = st.form_submit_button("Research this comparison", type="primary", width="stretch")
    if submitted:
        a_name, b_name = first.strip(), second.strip()
        if not a_name or not b_name:
            st.warning("Enter both product names to compare.")
        elif re.sub(r"\s+", " ", a_name.lower()) == re.sub(r"\s+", " ", b_name.lower()):
            st.warning("Enter two different products.")
        else:
            factor_text = ", ".join(lens) or "balanced student use"
            prompt = f"""Compare A: {a_name} and B: {b_name} for {student_context.strip() or 'a student'}. Budget: {budget_text.strip() or 'not specified'}. Factors: {factor_text}.
Return JSON exactly shaped like {{"items":[{{"product":"name and model","price":"observed price or Not verified","fit":"short fit phrase","strengths":["short keyword"],"tradeoffs":["short phrase"],"sources":[1]}}],"factors":[{{"factor":"factor name","edge":"A or B or Tie or Not verified","note":"short reason"}}],"choose_a_if":"short phrase","choose_b_if":"short phrase","verify_before_buying":["short check"],"summary":"short balanced takeaway"}}.
Include exactly two items, A then B. Give one factors row for each requested factor; use edge Not verified when the excerpts do not support a winner. If a budget was supplied, do not repeat it; show actual prices only. Keep the comparison balanced."""
            query = f"{a_name} vs {b_name} comparison review price {student_context.strip()} {YEAR}"
            with st.spinner("Researching both products and comparing sources…"):
                research = run_research(prompt, query)
            if research:
                entry = save_brief("Comparison", f"{a_name} vs {b_name}", research,
                                   budget=parse_budget_text(budget_text), labels=["Option A", "Option B"],
                                   icon=guess_icon(a_name))
                st.session_state["last_compare"] = entry["id"]
    show_last("compare")

else:
    st.markdown("<div class='eyebrow'>This session</div>", unsafe_allow_html=True)
    st.title("Saved briefs")
    history = st.session_state.get("history", [])
    if not history:
        st.info("Briefs you create appear here, so you can reopen or download them without spending more credits.")
    else:
        st.caption("Briefs are kept for this browser session only. Download any you want to keep.")
        labels = {e["id"]: f"{e['kind']} · {e['title']} · {e['created']}" for e in history}
        chosen = st.selectbox("Open a brief", list(labels), format_func=labels.get)
        if st.button("Clear saved briefs"):
            st.session_state["history"] = []
            st.rerun()
        entry = find_entry(chosen)
        if entry:
            st.write("")
            render_brief(entry)
