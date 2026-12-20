from concurrent.futures import ThreadPoolExecutor
import re
import time
import urllib.parse
import urllib.request
import feedparser
from flask import Flask, jsonify, render_template

app = Flask(__name__)

# Official IEBC Election Date & Time
ELECTION_DATA = {
    "title": "2027 KENYA GENERAL ELECTION",
    "subtitle": "OFFICIAL IEBC POLLING DAY",
    "date_display": "TUESDAY, AUGUST 10, 2027",
    "time_display": "VOTING STARTS AT 6:00 AM EAT",
    "target_iso": "2027-08-10T06:00:00+03:00",
}

def gnews_outlet(query):
    base = "https://" + "google.com" + "/rss/search"
    params = urllib.parse.urlencode(
        {"q": query, "hl": "en-KE", "gl": "KE", "ceid": "KE:en"}
    )
    return f"{base}?{params}"

# Full RSS XML Paths for Citizen Digital, Capital FM, NRG Radio & Nation FM
KENYA_SOURCES = {
    "CITIZEN DIGITAL": "https://" + "citizen.digital" + "/feed.xml",
    "CAPITAL FM": "https://" + "www.capitalfm.co.ke" + "/news/feed/",
    "NATION FM / AFRICA": "https://" + "nation.africa" + "/kenya/rss.xml",
    "NRG RADIO": gnews_outlet("NRG Radio Kenya"),
    "KENYA POLITICS": gnews_outlet("Kenya politics OR IEBC OR Parliament"),
}

INTL_SOURCES = {
    "BBC AFRICA": (
        "https://" + "feeds.bbci.co.uk" + "/news/world/africa/rss.xml"
    ),
    "AL JAZEERA": "https://" + "aljazeera.com" + "/xml/rss/all.xml",
}

def clean_html(raw_text):
    text = re.sub(r"<[^>]+>", " ", raw_text or "")
    return re.sub(r"\s+", " ", text).strip()

def fetch_feed(station, url, limit):
    items = []
    try:
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
            },
        )
        with urllib.request.urlopen(req, timeout=8) as response:
            xml_data = response.read()
        feed = feedparser.parse(xml_data)

        for entry in feed.entries[:limit]:
            raw_title = clean_html(getattr(entry, "title", ""))
            title = (
                raw_title.rsplit(" - ", 1)[0].strip()
                if " - " in raw_title
                else raw_title
            )

            raw_summary = getattr(entry, "summary", "") or getattr(
                entry, "description", ""
            )
            summary = clean_html(raw_summary)

            if (
                summary
                and summary.lower() != title.lower()
                and not summary.startswith(title[:25])
            ):
                snippet = (
                    summary[:130] + "..." if len(summary) > 130 else summary
                )
                story = f"{title} — {snippet}"
            else:
                story = title

            published_ts = (
                time.mktime(entry.published_parsed)
                if getattr(entry, "published_parsed", None)
                else 0
            )
            if story:
                items.append({
                    "station": station,
                    "story": story,
                    "timestamp": published_ts,
                })
    except Exception:
        pass
    return items

def get_all_station_news():
    kenya_articles, intl_articles = [], []
    with ThreadPoolExecutor(max_workers=7) as executor:
        k_futures = [
            executor.submit(fetch_feed, s, u, 3)
            for s, u in KENYA_SOURCES.items()
        ]
        i_futures = [
            executor.submit(fetch_feed, s, u, 2)
            for s, u in INTL_SOURCES.items()
        ]
        for f in k_futures:
            kenya_articles.extend(f.result())
        for f in i_futures:
            intl_articles.extend(f.result())

    kenya_articles.sort(key=lambda x: x["timestamp"], reverse=True)
    intl_articles.sort(key=lambda x: x["timestamp"], reverse=True)

    merged, k_idx, i_idx = [], 0, 0
    while k_idx < len(kenya_articles) or i_idx < len(intl_articles):
        for _ in range(3):
            if k_idx < len(kenya_articles):
                merged.append(kenya_articles[k_idx])
                k_idx += 1
        if i_idx < len(intl_articles):
            merged.append(intl_articles[i_idx])
            i_idx += 1

    seen, formatted = set(), []
    for art in merged:
        if art["story"] not in seen:
            seen.add(art["story"])
            formatted.append(f"[{art['station']}] {art['story']}")

    return (
        formatted[:18]
        if formatted
        else [
            "[IEBC] Kenya General Election set for Tuesday, August 10, 2027 at"
            " 6:00 AM EAT."
        ]
    )

@app.route("/")
def home():
    return render_template("index.html", election=ELECTION_DATA)

@app.route("/api/news")
def news_api():
    return jsonify({"headlines": get_all_station_news()})

if __name__ == "__main__":
    app.run(debug=True)
