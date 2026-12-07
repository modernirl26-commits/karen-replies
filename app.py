import re
from collections import Counter

import streamlit as st
from openai import OpenAI

st.set_page_config(page_title="Pattern Reverse Engineer", page_icon="🔍", layout="wide")

MODEL = "deepseek-chat"
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")

ANALYST = """You are an expert in voice analysis and social media writing craft.

You will receive (1) hard statistics calculated from real LinkedIn {kind} by one person, and (2) the {kind} themselves.
Reverse engineer the pattern behind them. Be specific and grounded ONLY in the examples. Never write generic advice.

Produce a report in markdown with these sections:

## The formula
The repeated structure, step by step (e.g. "1. reacts to one detail, 2. adds a short personal angle, 3. stops"). Say how consistent it is.

## Openers and closers
How they usually start and end. Name the actual patterns you see.

## Tone and attitude
Precise description. Not "friendly and professional".

## Rhythm and mechanics
Sentence length, punctuation, capitalization, emoji, line breaks, anything the stats confirm.

## Signature moves
The techniques that make it feel like this person (2 to 6 items), with a short quoted fragment from the samples as evidence for each.

## Things they never do
A concrete list of what is clearly absent.

## Variations
How the pattern changes between short and long {kind}, or by situation.

Use the statistics as ground truth. If the samples are too few or inconsistent for a point, say so."""

PROMPT_BUILDER = """You are a prompt engineer. Turn the pattern report below into a reusable system prompt that makes an AI write LinkedIn {kind} that follow exactly this pattern.

Rules:
- Write the prompt in second person ("You write...").
- Convert every finding into a clear, testable instruction, including the formula, length range, openers, tone, and the never-do list.
- Include the numbers from the report (length range, question rate, etc.).
- Do not include example texts. They will be appended separately.
- Output only the prompt, no commentary."""


def get_client():
    try:
        key = st.secrets.get("DEEPSEEK_API_KEY", "")
    except Exception:
        key = ""
    key = key or st.session_state.get("manual_key", "")
    if not key:
        return None
    return OpenAI(api_key=key, base_url="https://api.deepseek.com")


def ask(client, system, user, temperature=0.3, max_tokens=2500):
    r = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return r.choices[0].message.content.strip()


def split_samples(raw):
    parts = [p.strip() for p in raw.split("\n---\n")]
    if len(parts) == 1:
        parts = [p.strip() for p in raw.split("\n\n")]
    return [p for p in parts if p]


def compute_stats(samples):
    n = len(samples)
    wc = [len(s.split()) for s in samples]
    first = Counter(re.sub(r"[^\w']", "", s.split()[0].lower()) for s in samples)
    last_q = sum(s.rstrip().endswith("?") for s in samples)
    phrases = Counter()
    for s in samples:
        w = re.findall(r"[\w']+", s.lower())
        seen = {" ".join(w[i : i + 3]) for i in range(len(w) - 2)}
        phrases.update(seen)
    repeated = [(p, c) for p, c in phrases.most_common(40) if c >= 2][:10]
    lines = [
        f"Number of samples: {n}",
        f"Words per sample: avg {sum(wc)/n:.0f}, min {min(wc)}, max {max(wc)}",
        f"Ends with a question: {last_q}/{n}",
        f"Contains emoji: {sum(bool(EMOJI.search(s)) for s in samples)}/{n}",
        f"Contains line breaks: {sum(chr(10) in s for s in samples)}/{n}",
        f"Contains exclamation mark: {sum('!' in s for s in samples)}/{n}",
        f"Contains em dash: {sum(chr(8212) in s for s in samples)}/{n}",
        f"Contains hashtag: {sum('#' in s for s in samples)}/{n}",
        "Most common first words: " + ", ".join(f"{w} ({c})" for w, c in first.most_common(6)),
        "Repeated 3-word phrases: " + (", ".join(f"'{p}' ({c})" for p, c in repeated) or "none"),
    ]
    return "\n".join(lines)


def analyze(client, kind, samples):
    stats = compute_stats(samples)
    numbered = "\n\n".join(f"{kind.upper()} {i+1}:\n{s}" for i, s in enumerate(samples))
    report = ask(
        client,
        ANALYST.format(kind=kind),
        f"STATISTICS:\n{stats}\n\nSAMPLES:\n{numbered}",
    )
    prompt_body = ask(client, PROMPT_BUILDER.format(kind=kind), report, max_tokens=1500)
    examples = "\n\n".join(f"Example {i+1}:\n{s}" for i, s in enumerate(samples))
    final = f"{prompt_body}\n\nREAL EXAMPLES (match the pattern, never copy):\n{examples}"
    return stats, report, final


with st.sidebar:
    st.header("Settings")
    try:
        has_secret = bool(st.secrets.get("DEEPSEEK_API_KEY", ""))
    except Exception:
        has_secret = False
    if not has_secret:
        st.text_input("DeepSeek API key", type="password", key="manual_key")
    st.caption(f"Model: {MODEL}")

st.title("🔍 Pattern Reverse Engineer")
st.write("Paste real examples. Get the hidden formula behind them, plus a reusable prompt.")
st.caption("Separate each example with a line containing only ---   (8+ examples gives much better results)")

c1, c2 = st.columns(2)
with c1:
    comments_raw = st.text_area("Comments (on other people's posts)", height=320)
with c2:
    replies_raw = st.text_area("Replies (to comments on your own posts)", height=320)

if st.button("Reverse engineer", type="primary"):
    client = get_client()
    if not client:
        st.error("Add your DeepSeek API key first.")
    else:
        results = {}
        for kind, raw in (("comments", comments_raw), ("replies", replies_raw)):
            samples = split_samples(raw)
            if not samples:
                continue
            if len(samples) < 3:
                st.warning(f"Only {len(samples)} {kind}. Need at least 3, ideally 8+. Skipped.")
                continue
            with st.spinner(f"Analyzing {kind}..."):
                results[kind] = analyze(client, kind, samples)
        st.session_state["results"] = results

results = st.session_state.get("results", {})
if not results:
    st.stop()

for kind, (stats, report, final) in results.items():
    st.header(kind.capitalize())
    t1, t2, t3 = st.tabs(["Pattern report", "Reusable prompt", "Raw stats"])
    with t1:
        st.markdown(report)
        st.download_button("Download report", report, f"{kind}_pattern_report.md", key=f"r_{kind}")
    with t2:
        st.code(final, language="text")
        st.download_button("Download prompt", final, f"{kind}_prompt.txt", key=f"p_{kind}")
    with t3:
        st.code(stats, language="text")
