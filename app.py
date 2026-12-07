import hashlib
import json
import random
import re
from collections import Counter

import streamlit as st
from openai import OpenAI

st.set_page_config(page_title="Voice Cloner Lab", page_icon="🎤", layout="wide")

MODEL = "deepseek-chat"
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
MIN_SAMPLES = 3

# ================================================================ STYLE

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Fredoka:wght@400;500;600;700&display=swap');
html, body, .stApp, button, input, textarea { font-family: 'Fredoka', sans-serif !important; }
.stApp { background: linear-gradient(135deg,#fff4e0 0%,#ffe3f1 45%,#e3ecff 100%); }
[data-testid="stHeader"] { background: transparent; }
[data-testid="stSidebar"] { background: #fff7fb; border-right: 2px solid #2b2350; }
.stApp, .stApp p, .stApp label, .stApp li, .stApp h1, .stApp h2, .stApp h3,
.stApp [data-testid="stMarkdownContainer"], .stApp [data-testid="stCaptionContainer"],
.stApp summary, .stApp summary p, .stApp [data-testid="stMetricLabel"] { color: #2b2350; }

.hero { background: linear-gradient(120deg,#7c4dff,#ff5fa2 55%,#ff9a3c); border: 3px solid #2b2350;
  border-radius: 28px; padding: 28px 34px; box-shadow: 8px 8px 0 #2b2350; margin-bottom: 26px; }
.hero, .hero * { color: #fff !important; }
.hero-title { font-size: 2.6rem; font-weight: 700; line-height: 1.1; }
.hero-sub { font-size: 1.2rem; margin-top: 8px; opacity: .95; }

.step { font-size: 1.5rem; font-weight: 700; margin: 6px 0 2px; color: #2b2350; }
.badge { display: inline-block; background: #ffd23f; border: 2px solid #2b2350; border-radius: 50%;
  width: 38px; height: 38px; line-height: 34px; text-align: center; margin-right: 10px; box-shadow: 2px 2px 0 #2b2350; }
.hint { color: #6b5fa5 !important; font-size: 1rem; margin-bottom: 8px; }

[data-testid="stVerticalBlockBorderWrapper"] { background: #fff; border: 2px solid #2b2350 !important;
  border-radius: 24px !important; box-shadow: 6px 6px 0 #2b2350; padding: 8px 10px; }

.stTextArea textarea, .stTextInput input { background: #fff !important; color: #2b2350 !important;
  border: 2px solid #ffc2df !important; border-radius: 16px !important; }
.stTextArea textarea:focus, .stTextInput input:focus { border-color: #ff5fa2 !important;
  box-shadow: 0 0 0 4px rgba(255,95,162,.22) !important; }

.stButton > button, .stDownloadButton > button { border-radius: 999px; font-weight: 600; background: #fff;
  color: #2b2350; border: 2px solid #2b2350; box-shadow: 0 4px 0 #2b2350; transition: transform .12s, box-shadow .12s; }
.stButton > button:hover, .stDownloadButton > button:hover { transform: translateY(-2px); box-shadow: 0 6px 0 #2b2350;
  border-color: #2b2350; color: #2b2350; }
.stButton > button:active { transform: translateY(3px); box-shadow: 0 1px 0 #2b2350; }
.stButton > button[kind="primary"], [data-testid="stBaseButton-primary"] {
  background: linear-gradient(90deg,#ff5fa2,#ff9a3c) !important; border: 2px solid #2b2350 !important; }
.stButton > button[kind="primary"] p, [data-testid="stBaseButton-primary"] p { color: #fff !important; }

[data-testid="stMetric"] { background: #fff; border: 2px solid #2b2350; border-radius: 18px; padding: 10px 14px;
  box-shadow: 3px 3px 0 #2b2350; }
[data-testid="stMetricValue"] { color: #ff5fa2 !important; font-weight: 700; }

[data-testid="stExpander"] { background: #fff; border: 2px solid #2b2350 !important; border-radius: 16px; }
.stTabs [data-baseweb="tab"] { font-weight: 600; font-size: 1.05rem; }
.stTabs [aria-selected="true"] { color: #ff5fa2 !important; }

.card-title { font-size: 1.25rem; font-weight: 700; color: #2b2350; }
.card-sub { color: #6b5fa5 !important; font-size: .95rem; min-height: 44px; }
</style>
"""

# ================================================================ PROMPTS

KIND_LABEL = {"replies": "💬 Reply prompt", "comments": "🗨️ Comment prompt", "posts": "📝 Post-style prompt"}

KIND_DESC = {
    "replies": "replies that {c} wrote to comments on LinkedIn posts",
    "comments": "comments that {c} wrote on other people's LinkedIn posts",
    "posts": "LinkedIn posts written by {c}",
}

EXTRA_SECTION = {
    "replies": """## How the reply adapts to the comment
How the reply changes depending on the type of comment (praise, question, pushback, short or long comment, tagging). Give each type you can actually see in the samples.""",
    "comments": """## How the comment connects to the post
What part of the post gets picked up, how the comment relates to it (agree, add, challenge, share a story), and how much of the post is referenced.""",
    "posts": """## Post structure
The hook, the body flow, line break habits, and how the post ends (CTA, question, none).""",
}

ANALYST = """You are an expert in voice analysis and social media writing craft.

You will receive hard statistics calculated by code and then real examples of {desc}.
Reverse engineer the pattern behind them. Be specific and grounded ONLY in the examples. Never give generic writing advice.

Produce a markdown report with these sections:

## The formula
The repeated structure, step by step. Say how consistent it is.

## Openers and closers
How they usually start and end. Name the real patterns you see.

## Tone and attitude
Precise description. "Friendly and professional" is useless.

## Rhythm and mechanics
Sentence length, punctuation, capitalization, emoji, line breaks. Use the statistics as ground truth.

{extra}

## Signature moves
2 to 6 techniques that make it sound like this person, each with a short quoted fragment from the samples as evidence.

## Things they never do
A concrete list of what is clearly absent.
{contrast}
If the samples are too few or inconsistent to support a point, say so instead of guessing."""

CONTRAST_SECTION = """
## What sets {c} apart from other people
You are also given other people's comments from the same threads. Compare them with {c}'s writing and state what is distinctive about {c}."""

PROMPT_BUILDER = """You are a prompt engineer. Turn the pattern report below into a reusable system prompt that makes an AI write {desc} in exactly this pattern.

Rules:
- Write in second person ("You write...").
- Convert every finding into a clear, testable instruction: the formula, length range, openers, closers, tone, signature moves, and the never-do list.
- Include the actual numbers from the report.
- Do not include example texts. They are appended separately.
- Output only the prompt."""

INPUT_NOTE = {
    "replies": "INPUT you will receive: the original post and one comment on it.\nOUTPUT: only the reply text. No quotes, no labels, no explanation.",
    "comments": "INPUT you will receive: someone's LinkedIn post.\nOUTPUT: only the comment text. No quotes, no labels, no explanation.",
    "posts": "INPUT you will receive: a topic or rough idea.\nOUTPUT: only the post text. No labels, no explanation.",
}

EXTRACTOR = """You will receive a LinkedIn post together with its comment section, copied straight from LinkedIn, so it is messy: names, headlines, connection badges, timestamps, "Like", "Reply", reaction counts and "see more" may appear.

The CREATOR is: {NAME}
Everyone else is just another commenter.

Work out who wrote the post, then return JSON only, with exactly this shape:
{"post_text": "...", "post_by_creator": true or false,
 "creator_comments": ["..."],
 "creator_replies": [{"replying_to": "...", "text": "..."}],
 "other_comments": ["..."]}

Rules:
- post_text: the post itself. post_by_creator is true only if the CREATOR wrote the post.
- creator_comments: comments the CREATOR wrote directly on the post (not replies to someone).
- creator_replies: every reply the CREATOR wrote to someone's comment. replying_to = the text of the comment being answered.
- other_comments: top-level comments written by other people (text only, up to 15).
- Copy the actual words exactly. Remove interface junk (names, headlines, timestamps, Like, Reply, counts). Never rewrite or invent text.
- A reply usually starts with the person's @name or follows that person's comment. If you cannot tell who wrote something, leave it out.
- Match the CREATOR by name even if only the first name or a slightly different spelling shows."""

# ================================================================ HELPERS


def get_client():
    try:
        key = st.secrets.get("DEEPSEEK_API_KEY", "")
    except Exception:
        key = ""
    key = key or st.session_state.get("manual_key", "")
    if not key:
        return None
    return OpenAI(api_key=key, base_url="https://api.deepseek.com")


def ask(client, system, user, temperature=0.3, max_tokens=3000, json_mode=False):
    kw = {"response_format": {"type": "json_object"}} if json_mode else {}
    r = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=temperature,
        max_tokens=max_tokens,
        **kw,
    )
    return r.choices[0].message.content.strip()


def strs(x):
    return [s.strip() for s in x if isinstance(s, str) and s.strip()] if isinstance(x, list) else []


def parse_extraction(raw):
    raw = re.sub(r"^```(?:json)?|```$", "", raw.strip(), flags=re.M).strip()
    d = json.loads(raw)
    replies = []
    for r in d.get("creator_replies", []) if isinstance(d.get("creator_replies"), list) else []:
        if isinstance(r, dict) and isinstance(r.get("text"), str) and r["text"].strip():
            replies.append({"text": r["text"].strip(), "replying_to": str(r.get("replying_to") or "").strip()})
        elif isinstance(r, str) and r.strip():
            replies.append({"text": r.strip(), "replying_to": ""})
    return {
        "post_text": str(d.get("post_text") or "").strip(),
        "post_by_creator": bool(d.get("post_by_creator")),
        "creator_comments": strs(d.get("creator_comments")),
        "creator_replies": replies,
        "other_comments": strs(d.get("other_comments")),
    }


def compute_stats(texts):
    n = len(texts)
    wc = [len(t.split()) for t in texts]
    first = Counter(re.sub(r"[^\w']", "", t.split()[0].lower()) for t in texts)
    phrases = Counter()
    for t in texts:
        w = re.findall(r"[\w']+", t.lower())
        phrases.update({" ".join(w[i : i + 3]) for i in range(len(w) - 2)})
    repeated = [(p, c) for p, c in phrases.most_common(40) if c >= 2][:10]
    return "\n".join(
        [
            f"Number of samples: {n}",
            f"Words per sample: avg {sum(wc)/n:.0f}, min {min(wc)}, max {max(wc)}",
            f"Ends with a question: {sum(t.rstrip().endswith('?') for t in texts)}/{n}",
            f"Contains emoji: {sum(bool(EMOJI.search(t)) for t in texts)}/{n}",
            f"Contains line breaks: {sum(chr(10) in t for t in texts)}/{n}",
            f"Contains exclamation mark: {sum('!' in t for t in texts)}/{n}",
            f"Contains em dash: {sum(chr(8212) in t for t in texts)}/{n}",
            f"Contains hashtag: {sum('#' in t for t in texts)}/{n}",
            "Most common first words: " + ", ".join(f"{w} ({c})" for w, c in first.most_common(6)),
            "Repeated 3-word phrases: " + (", ".join(f"'{p}' ({c})" for p, c in repeated) or "none"),
        ]
    )


def analyze(client, kind, items, others, creator):
    desc = KIND_DESC[kind].format(c=creator)
    stats = compute_stats([i["text"] for i in items])
    blocks = []
    for n, it in enumerate(items, 1):
        ctx = f"[Context: {it['context'][:700]}]\n" if it["context"] else ""
        blocks.append(f"SAMPLE {n}:\n{ctx}{it['text']}")
    user = f"STATISTICS:\n{stats}\n\nSAMPLES:\n\n" + "\n\n".join(blocks)
    if others:
        user += "\n\nOTHER PEOPLE'S COMMENTS (for contrast only, NOT the target voice):\n" + "\n".join(
            f"- {o}" for o in others[:25]
        )
    system = ANALYST.format(
        desc=desc,
        extra=EXTRA_SECTION[kind],
        contrast=CONTRAST_SECTION.format(c=creator) if others else "",
    )
    report = ask(client, system, user)
    body = ask(client, PROMPT_BUILDER.format(desc=desc), report, max_tokens=2000)
    ex = []
    for n, it in enumerate(items, 1):
        ctx = f"[Context]\n{it['context'][:700]}\n[{creator}'s response]\n" if it["context"] else ""
        ex.append(f"Example {n}:\n{ctx}{it['text']}")
    final = (
        f"{body}\n\nREAL EXAMPLES BY {creator.upper()} (match the pattern, never copy):\n\n"
        + "\n\n".join(ex)
        + f"\n\n{INPUT_NOTE[kind]}"
    )
    return stats, report, final


# ================================================================ STATE

ss = st.session_state
if "counter" not in ss:
    ss.counter = 2
    ss.threads = [1, 2]
    ss.extracted = {}
    ss.results = {}


def add_thread():
    ss.counter += 1
    ss.threads.append(ss.counter)


def remove_thread(tid):
    ss.threads = [t for t in ss.threads if t != tid]
    ss.extracted.pop(tid, None)


def txt(key):
    return (ss.get(key) or "").strip()


def sig(creator, text):
    return hashlib.md5(f"{creator}||{text}".encode()).hexdigest()


def scan(client, creator):
    """Extract every thread that is new or changed. Returns list of error strings."""
    errors = []
    for n, tid in enumerate(ss.threads, 1):
        text = txt(f"th_{tid}")
        if not text:
            continue
        s = sig(creator, text)
        if tid in ss.extracted and ss.extracted[tid]["sig"] == s:
            continue
        try:
            raw = ask(
                client,
                EXTRACTOR.replace("{NAME}", creator),
                text[:20000],
                temperature=0,
                max_tokens=6000,
                json_mode=True,
            )
            ss.extracted[tid] = {"sig": s, "data": parse_extraction(raw)}
        except Exception as e:  # noqa: BLE001
            errors.append(f"Thread {n} could not be read ({type(e).__name__}). Try again or trim the thread.")
    return errors


def collect(creator):
    out = {
        "replies": [], "comments": [], "posts": [],
        "others_r": [], "others_c": [], "threads": 0,
    }
    for tid in ss.threads:
        text = txt(f"th_{tid}")
        ent = ss.extracted.get(tid)
        if not text or not ent or ent["sig"] != sig(creator, text):
            continue
        d = ent["data"]
        out["threads"] += 1
        post = d["post_text"]
        if d["post_by_creator"] and post:
            out["posts"].append({"text": post, "context": ""})
        for r in d["creator_replies"]:
            ctx = (f"Post: {post[:400]}\n" if post else "") + (f"Comment: {r['replying_to']}" if r["replying_to"] else "")
            out["replies"].append({"text": r["text"], "context": ctx.strip()})
            if r["replying_to"]:
                out["others_r"].append(r["replying_to"])
        for c in d["creator_comments"]:
            out["comments"].append({"text": c, "context": f"Post: {post[:700]}" if post else ""})
        (out["others_r"] if d["post_by_creator"] else out["others_c"]).extend(d["other_comments"])
    out["others_r"] = list(dict.fromkeys(out["others_r"]))
    out["others_c"] = list(dict.fromkeys(out["others_c"]))
    return out


LOADING = [
    "Reading between the lines… 🕵️", "Sniffing out the voice… 🐶", "Decoding the vibe… 🎧",
    "Teaching the robot manners… 🤖", "Stealing the secret sauce… 🧪",
]


def prepare(creator):
    client = get_client()
    if not client:
        st.error("🔑 Add your DeepSeek API key in the sidebar first!")
        return None
    if not creator:
        st.error("🎭 Tell me who we're cloning in step 1!")
        return None
    if not any(txt(f"th_{t}") for t in ss.threads):
        st.error("🧵 Paste at least one thread in step 2!")
        return None
    with st.spinner(random.choice(LOADING)):
        for e in scan(client, creator):
            st.warning(e)
    return client


def run_build(kind, creator):
    client = prepare(creator)
    if not client:
        return
    data = collect(creator)
    items = data[kind]
    others = {"replies": data["others_r"], "comments": data["others_c"], "posts": []}[kind]
    if len(items) < MIN_SAMPLES:
        st.error(
            f"Only found {len(items)} usable examples. I need at least {MIN_SAMPLES} (10+ is the dream). "
            "Add more threads or check the scan results 👀"
        )
        return
    with st.spinner(random.choice(LOADING)):
        ss.results[kind] = analyze(client, kind, items, others, creator)
    st.balloons()


def show_results(kind):
    stats, report, final = ss.results[kind]
    st.markdown(f"### {KIND_LABEL[kind]} is ready 🎉")
    t1, t2, t3 = st.tabs(["🧠 Pattern report", "📋 Copy-paste prompt", "📊 Raw stats"])
    with t1:
        st.markdown(report)
        st.download_button("⬇️ Download report", report, f"{kind}_report.md", key=f"dl_r_{kind}")
    with t2:
        st.code(final, language="text")
        st.download_button("⬇️ Download prompt", final, f"{kind}_prompt.txt", key=f"dl_p_{kind}")
    with t3:
        st.code(stats, language="text")


# ================================================================ UI

st.markdown(CSS, unsafe_allow_html=True)

with st.sidebar:
    st.markdown("### ⚙️ Settings")
    try:
        has_secret = bool(st.secrets.get("DEEPSEEK_API_KEY", ""))
    except Exception:
        has_secret = False
    if has_secret:
        st.success("API key loaded ✅")
    else:
        st.text_input("🔑 DeepSeek API key", type="password", key="manual_key")
    st.caption(f"Brain: {MODEL}")

st.markdown(
    """<div class="hero"><div class="hero-title">🎤 Voice Cloner Lab</div>
    <div class="hero-sub">Paste the thread. Catch the voice. Steal the vibe (legally) ✨</div></div>""",
    unsafe_allow_html=True,
)

# ---- step 1
with st.container(border=True):
    st.markdown('<div class="step"><span class="badge">1</span>Who are we cloning? 🎭</div>', unsafe_allow_html=True)
    st.markdown('<div class="hint">Type their name the way it shows on LinkedIn. Everyone else in the thread = just a commenter.</div>', unsafe_allow_html=True)
    creator = st.text_input("Creator name", key="creator", placeholder="e.g. Cheri", label_visibility="collapsed").strip()

st.write("")

# ---- step 2
with st.container(border=True):
    st.markdown('<div class="step"><span class="badge">2</span>Drop in the threads 🧵</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="hint">Copy EVERYTHING from LinkedIn: the post, all comments, all replies, names included. '
        "One box per post. Works for her own posts <b>and</b> posts where she commented. "
        "More threads = smarter prompts 🧠 (aim for 10+)</div>",
        unsafe_allow_html=True,
    )
    for n, tid in enumerate(list(ss.threads), 1):
        a, b = st.columns([12, 1])
        a.text_area(
            f"Thread {n} 🧵",
            key=f"th_{tid}",
            height=180,
            placeholder="Paste the whole thing here. I'll figure out who said what 🕵️",
        )
        b.write("")
        b.write("")
        b.button("🗑️", key=f"rm_{tid}", on_click=remove_thread, args=(tid,), help="Remove this thread")
    st.button("➕ Add another thread", key="add_thread", on_click=add_thread)

st.write("")

# ---- step 3
with st.container(border=True):
    st.markdown('<div class="step"><span class="badge">3</span>Check what I found 🔎</div>', unsafe_allow_html=True)
    st.markdown('<div class="hint">Optional, but smart. Make sure I picked the right person\'s words!</div>', unsafe_allow_html=True)
    if st.button("🔎 Scan my threads", key="scan_btn"):
        c = prepare(creator)
        if c:
            st.toast("Scan complete! 🎉")
    data = collect(creator)
    m = st.columns(5)
    m[0].metric("🧵 Threads", data["threads"])
    m[1].metric("💬 Replies", len(data["replies"]))
    m[2].metric("🗨️ Comments", len(data["comments"]))
    m[3].metric("📝 Posts", len(data["posts"]))
    m[4].metric("👥 Others' comments", len(data["others_r"]) + len(data["others_c"]))
    with st.expander("👀 Peek at what I picked out as hers"):
        if not (data["replies"] or data["comments"] or data["posts"]):
            st.write("Nothing yet. Hit **Scan my threads** first!")
        for title, key in (("💬 Replies", "replies"), ("🗨️ Comments", "comments"), ("📝 Posts", "posts")):
            if data[key]:
                st.markdown(f"**{title}**")
                for it in data[key]:
                    st.markdown(f"- {it['text'][:300]}")

st.write("")

# ---- step 4
with st.container(border=True):
    st.markdown('<div class="step"><span class="badge">4</span>Make the magic 🪄</div>', unsafe_allow_html=True)
    cols = st.columns(3)
    cards = [
        ("replies", "💬 Reply prompt", "How she answers people who comment on a post.", "build_replies", True),
        ("comments", "🗨️ Comment prompt", "How she comments on other people's posts.", "build_comments", False),
        ("posts", "📝 Post style", "How she writes her own posts.", "build_posts", False),
    ]
    for col, (kind, title, sub, key, primary) in zip(cols, cards):
        with col:
            st.markdown(f'<div class="card-title">{title}</div><div class="card-sub">{sub}</div>', unsafe_allow_html=True)
            if st.button(f"✨ Build it", key=key, type="primary" if primary else "secondary", use_container_width=True):
                run_build(kind, creator)

for kind in ("replies", "comments", "posts"):
    if kind in ss.results:
        st.write("")
        with st.container(border=True):
            show_results(kind)
