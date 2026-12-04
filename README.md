# Insight Ed

Insight Ed is a student-first technology research prototype. It uses Tavily for focused web search and Groq to summarize the returned source excerpts. Recommendations use a user-entered budget range rather than a fixed-price catalog, and every pick links back to the sources that support it.

## Run locally

Requires Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python3 -m pip install -r requirements.txt
streamlit run app.py
```

## API keys

Insight Ed needs two keys in `.streamlit/secrets.toml`:

```toml
TAVILY_API_KEY = "your-tavily-key"
GROQ_API_KEY = "your-groq-key"
# Optional: override the summary model (default: openai/gpt-oss-20b)
# GROQ_MODEL = "openai/gpt-oss-20b"
```

- Create a **Tavily** key at [app.tavily.com](https://app.tavily.com). Basic search uses 1 credit. Check [Tavily pricing](https://www.tavily.com/pricing) for current free-plan terms.
- Create or reuse a **Groq** key from [Groq Console](https://console.groq.com/keys).

Keep both keys private. `.streamlit/secrets.toml` is excluded from Git. Never paste keys into `app.py` or chat.

## API usage per brief

| Action | Tavily | Groq |
|---|---|---|
| New brief (any page), including product photos | 1 basic search (1 credit) | 1 chat completion |
| Same request again within 6 hours | 0 (cached) | 0 (cached) |
| Reopening or downloading a saved brief | 0 | 0 |

- The Groq client runs with `max_retries=0`, so a failed call never silently spends more quota.
- If the model returns slightly malformed JSON, the app recovers the draft from the error response instead of making a second call.
- Product photos come from the same Tavily search (`include_images`), so they need no extra request. Tavily credits depend only on search depth, and the app reads the credits Tavily actually reports.
- Turn off **Reuse identical searches** in the sidebar to force fresh results.
- The sidebar shows how many credits and calls this session has used.

## Features

- **Product photos:** each card shows a picture of the product. The app tries three things in order: the photo Groq matched to the product from the image descriptions, then a photo whose description or file name matches the product name, then a photo from a source that supports the pick. If none of these works, or the image site blocks it, a category icon is shown instead.
- **Easy to scan:** a top pick with a large photo, then other options; a big "VS" layout for comparisons; a photo gallery on product research; one-click example searches; plain-language headings ("Why it suits you", "Watch out for", "Before you pay, check").

- **Research a product:** price, student fit, strengths, trade-offs, what reviewers praise and criticise, and a checklist of things to confirm before buying.
- **Get recommendations:** 3–5 options for your market, budget, course and priorities. Each observed price is checked against your range on your own machine, with no extra API call: *Within / Above / Below your range* or *Price not verified*.
- **Compare products:** two options side by side, a factor-by-factor table showing which one has the edge on each priority you picked, and "Choose A if / Choose B if" guidance.
- **Evidence linking:** each card shows which numbered sources (S1–S5) support it, plus an evidence-strength rating worked out from source coverage and verified prices.
- **Saved briefs:** every brief in the session can be reopened without spending credits and downloaded as Markdown.

## Evidence and limits

The app summarizes public web search excerpts. It does not scrape every retailer or analyze a comprehensive review database, so coverage varies. Photos are loaded straight from the source websites and may show a different colour or configuration. The budget check reads the price text the model reported and does not convert currencies. Generated summaries can be incomplete or wrong: open the linked sources and confirm the exact model, configuration, current price and availability before buying.
