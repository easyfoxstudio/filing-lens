#!/usr/bin/env python3
"""
FilingLens AI — SEC Filing Summarizer for Regular Investors

Upload or link a SEC filing (10-K, 10-Q, 8-K, earnings transcript)
and get a plain-English summary with risk highlights.

MVP: Streamlit web app. Free: basic summary. Paid: detailed analysis.
"""

import streamlit as st
import urllib.request
import json
import re
from datetime import datetime

# --- Page Config ---
st.set_page_config(
    page_title="FilingLens AI — Understand Any SEC Filing in 30 Seconds",
    page_icon="🔍",
    layout="wide",
)

st.markdown("""
<style>
    .main-header { font-size: 2.5rem; font-weight: 700; }
    .sub-header { font-size: 1.1rem; color: #666; margin-top: -10px; }
    .summary-box {
        background: #f0fdf4; border: 1px solid #bbf7d0;
        border-radius: 12px; padding: 1.5rem; margin: 1rem 0;
    }
    .risk-box {
        background: #fef2f2; border: 1px solid #fecaca;
        border-radius: 12px; padding: 1.5rem; margin: 1rem 0;
    }
    .metric-box {
        background: #eff6ff; border: 1px solid #bfdbfe;
        border-radius: 12px; padding: 1.5rem; margin: 1rem 0;
    }
</style>
""", unsafe_allow_html=True)

EDGAR_HEADERS = {"User-Agent": "FilingLens research@filinglens.ai"}

# --- Popular companies CIK lookup ---
POPULAR_CIKS = {
    "AAPL": "0000320193", "MSFT": "0000789019", "GOOGL": "0001652044",
    "AMZN": "0001018724", "NVDA": "0001045810", "TSLA": "0001318605",
    "META": "0001326801", "JPM": "0000019617", "V": "0001403161",
    "JNJ": "0000200406", "WMT": "0000104169", "PG": "0000080424",
    "UNH": "0000731766", "HD": "0000354950", "DIS": "0001744489",
    "NFLX": "0001065280", "AMD": "0000002488", "INTC": "0000050863",
    "CRM": "0001108524", "PYPL": "0001633917",
}


def search_company(query: str) -> list[dict]:
    """Search for a company on SEC EDGAR."""
    url = f"https://efts.sec.gov/LATEST/search-index?q={urllib.parse.quote(query)}&from=0&size=5"
    req = urllib.request.Request(url, headers=EDGAR_HEADERS)
    try:
        resp = urllib.request.urlopen(req, timeout=10)
        data = json.loads(resp.read())
        hits = data.get("hits", {}).get("hits", [])
        return hits[:5]
    except Exception:
        return []


def get_company_filings(cik: str, form_type: str = None) -> list[dict]:
    """Get recent filings for a company by CIK."""
    cik_padded = cik.zfill(10)
    url = f"https://data.sec.gov/submissions/CIK{cik_padded}.json"
    req = urllib.request.Request(url, headers=EDGAR_HEADERS)
    try:
        resp = urllib.request.urlopen(req, timeout=15)
        data = json.loads(resp.read())
        recent = data.get("filings", {}).get("recent", {})
        company_name = data.get("name", "Unknown")

        filings = []
        forms = recent.get("form", [])
        dates = recent.get("filingDate", [])
        accessions = recent.get("accessionNumber", [])
        descriptions = recent.get("primaryDocDescription", [])
        docs = recent.get("primaryDocument", [])

        for i in range(min(len(forms), 50)):
            if form_type and forms[i] not in form_type.split(","):
                continue
            filings.append({
                "form": forms[i],
                "date": dates[i],
                "accession": accessions[i].replace("-", ""),
                "accession_raw": accessions[i],
                "description": descriptions[i] if i < len(descriptions) else "",
                "document": docs[i] if i < len(docs) else "",
                "company": company_name,
                "cik": cik_padded,
            })
        return filings
    except Exception as e:
        st.error(f"Error fetching filings: {e}")
        return []


def fetch_filing_text(cik: str, accession: str, document: str) -> str:
    """Fetch the actual filing document text from EDGAR."""
    url = f"https://www.sec.gov/Archives/edgar/data/{cik.lstrip('0')}/{accession}/{document}"
    req = urllib.request.Request(url, headers=EDGAR_HEADERS)
    try:
        resp = urllib.request.urlopen(req, timeout=30)
        content = resp.read().decode("utf-8", errors="ignore")
        # Strip HTML tags for basic text extraction
        text = re.sub(r"<[^>]+>", " ", content)
        text = re.sub(r"\s+", " ", text)
        return text[:50000]  # Limit to ~50K chars for processing
    except Exception as e:
        return f"Error fetching document: {e}"


def generate_summary(text: str, form_type: str) -> dict:
    """Generate a structured summary from filing text.

    MVP uses keyword extraction. V2 will use Claude API.
    """
    text_lower = text.lower()

    # Extract key financial figures
    revenue_patterns = [
        r"(?:total\s+)?(?:net\s+)?revenue[s]?\s+(?:was|were|of|totaled)?\s*\$?([\d,]+\.?\d*)\s*(million|billion|thousand)?",
        r"(?:total\s+)?(?:net\s+)?sales\s+(?:was|were|of|totaled)?\s*\$?([\d,]+\.?\d*)\s*(million|billion|thousand)?",
    ]

    net_income_patterns = [
        r"net\s+income\s+(?:was|were|of|totaled)?\s*\$?([\d,]+\.?\d*)\s*(million|billion|thousand)?",
    ]

    # Risk keywords
    risk_keywords = [
        "risk factor", "uncertainty", "adverse", "litigation", "regulatory",
        "decline", "loss", "impairment", "default", "bankruptcy",
        "cybersecurity", "supply chain", "inflation", "recession",
        "competitive pressure", "market volatility",
    ]

    # Positive keywords
    positive_keywords = [
        "growth", "increased", "improvement", "strong demand", "exceeded expectations",
        "record revenue", "expanded", "innovation", "strategic acquisition",
        "market share gain", "efficiency", "margin expansion",
    ]

    risk_count = sum(1 for k in risk_keywords if k in text_lower)
    positive_count = sum(1 for k in positive_keywords if k in text_lower)

    # Determine sentiment
    if positive_count > risk_count * 1.5:
        sentiment = "Positive"
        sentiment_emoji = "🟢"
    elif risk_count > positive_count * 1.5:
        sentiment = "Cautious"
        sentiment_emoji = "🟡"
    else:
        sentiment = "Neutral"
        sentiment_emoji = "⚪"

    # Find mentioned risks
    found_risks = [k.title() for k in risk_keywords if k in text_lower]
    found_positives = [k.title() for k in positive_keywords if k in text_lower]

    return {
        "sentiment": sentiment,
        "sentiment_emoji": sentiment_emoji,
        "risk_count": risk_count,
        "positive_count": positive_count,
        "found_risks": found_risks[:8],
        "found_positives": found_positives[:8],
        "text_length": len(text),
        "form_type": form_type,
    }


# --- Main App ---
st.markdown('<p class="main-header">🔍 FilingLens AI</p>', unsafe_allow_html=True)
st.markdown('<p class="sub-header">Understand any SEC filing in 30 seconds. No finance degree required.</p>', unsafe_allow_html=True)
st.markdown("---")

# Sidebar
with st.sidebar:
    st.header("🔎 Look Up a Company")

    # Quick access
    st.markdown("**Popular Companies**")
    selected_company = st.selectbox(
        "Select a company",
        options=[""] + list(POPULAR_CIKS.keys()),
        format_func=lambda x: f"{x}" if x else "Choose a company...",
    )

    st.markdown("**Or enter a ticker**")
    custom_ticker = st.text_input("Ticker symbol", placeholder="e.g. AAPL").upper().strip()

    filing_filter = st.selectbox(
        "Filing type",
        options=["All", "10-K (Annual)", "10-Q (Quarterly)", "8-K (Current Events)"],
    )
    form_map = {
        "All": None,
        "10-K (Annual)": "10-K",
        "10-Q (Quarterly)": "10-Q",
        "8-K (Current Events)": "8-K",
    }

    st.markdown("---")
    st.markdown("### 💎 Pro Features")
    st.markdown("""
    - ✅ **AI-powered plain-English summary**
    - ✅ Risk scoring & red flag detection
    - ✅ Competitor comparison
    - ✅ Earnings call transcript analysis
    - ✅ Email alerts for new filings
    - ✅ Export to PDF
    """)
    st.link_button("🚀 Get Pro — $12/mo", "https://gumroad.com")

# Main content
ticker = custom_ticker or selected_company

if ticker:
    cik = POPULAR_CIKS.get(ticker)
    if not cik:
        st.warning(f"Ticker '{ticker}' not in our database yet. Try one of the popular companies for now.")
    else:
        with st.spinner(f"Fetching filings for {ticker}..."):
            form_type = form_map.get(filing_filter)
            filings = get_company_filings(cik, form_type)

        if filings:
            company_name = filings[0]["company"]
            st.markdown(f"### 📁 {company_name} ({ticker}) — Recent Filings")

            # Show filing list
            for i, filing in enumerate(filings[:10]):
                col1, col2, col3 = st.columns([2, 3, 2])
                with col1:
                    st.markdown(f"**{filing['form']}**")
                with col2:
                    desc = filing['description'] or filing['form']
                    st.markdown(f"{desc}")
                with col3:
                    st.markdown(f"📅 {filing['date']}")

                if st.button(f"📖 Analyze this filing", key=f"analyze_{i}"):
                    with st.spinner("Fetching and analyzing filing..."):
                        text = fetch_filing_text(
                            filing["cik"], filing["accession"], filing["document"]
                        )
                        if text.startswith("Error"):
                            st.error(text)
                        else:
                            summary = generate_summary(text, filing["form"])

                            st.markdown("---")
                            st.markdown(f"## Analysis: {filing['form']} ({filing['date']})")

                            # Sentiment
                            col_a, col_b, col_c = st.columns(3)
                            with col_a:
                                st.metric("Sentiment", f"{summary['sentiment_emoji']} {summary['sentiment']}")
                            with col_b:
                                st.metric("Risk Signals", summary["risk_count"])
                            with col_c:
                                st.metric("Positive Signals", summary["positive_count"])

                            # Risks
                            if summary["found_risks"]:
                                st.markdown('<div class="risk-box">', unsafe_allow_html=True)
                                st.markdown("#### ⚠️ Risk Factors Detected")
                                for risk in summary["found_risks"]:
                                    st.markdown(f"- {risk}")
                                st.markdown("</div>", unsafe_allow_html=True)

                            # Positives
                            if summary["found_positives"]:
                                st.markdown('<div class="summary-box">', unsafe_allow_html=True)
                                st.markdown("#### ✅ Positive Signals")
                                for pos in summary["found_positives"]:
                                    st.markdown(f"- {pos}")
                                st.markdown("</div>", unsafe_allow_html=True)

                            # Pro upsell
                            st.markdown('<div class="metric-box">', unsafe_allow_html=True)
                            st.markdown("#### 💎 Want the full AI-powered analysis?")
                            st.markdown("""
                            **Pro members get:**
                            - Plain-English summary of the entire filing
                            - Key financial metrics extracted & compared to peers
                            - Red flag scoring with severity ratings
                            - "What this means for your investment" section
                            """)
                            st.link_button("Unlock Full Analysis — $12/mo", "https://gumroad.com")
                            st.markdown("</div>", unsafe_allow_html=True)

                st.markdown("---")
        else:
            st.info(f"No {filing_filter} filings found for {ticker}.")

else:
    # Landing page
    st.markdown("""
    ### 🎯 What is FilingLens?

    Every quarter, public companies file reports with the SEC — 10-K, 10-Q, 8-K filings
    that are **packed with critical information** about the company's health.

    **The problem?** These filings are 100+ pages of dense legal and financial jargon.

    **FilingLens solves this.** Select a company, pick a filing, and get:

    - 📊 **Sentiment analysis** — Is the tone positive or cautious?
    - ⚠️ **Risk detection** — What red flags are buried in the filing?
    - ✅ **Positive signals** — What's going well?
    - 💡 **Plain-English summary** — What does this actually mean? *(Pro)*

    ### 🚀 Get Started

    👈 **Select a company** from the sidebar to begin.

    ---

    ### 💰 Pricing

    | Feature | Free | Pro ($12/mo) |
    |---------|------|-------------|
    | View filings | ✅ | ✅ |
    | Sentiment analysis | ✅ | ✅ |
    | Risk/positive signal detection | ✅ | ✅ |
    | AI plain-English summary | ❌ | ✅ |
    | Financial metrics extraction | ❌ | ✅ |
    | Peer comparison | ❌ | ✅ |
    | Email alerts for new filings | ❌ | ✅ |
    | PDF export | ❌ | ✅ |
    """)
