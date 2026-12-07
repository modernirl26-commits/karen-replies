import re
from collections import Counter

import streamlit as st
from openai import OpenAI

st.set_page_config(page_title="Voice Pattern Reverse Engineer", page_icon="🔍", layout="wide")

MODEL = "deepseek-chat"
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
MIN_SAMPLES = 3

# ---------------------------------------------------------------- prompts

KIND_DESC = {
    "replies": "replies that {c} wrote to comments on {c}'s own LinkedIn posts",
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

# ---------------------------------------------------------------- helpers


def get_client():
    try:
        key = st.secrets.get("DEEPSEEK_API_KEY", "")
    except Exception:
        key = ""
    key = key or st.session_state.get("manual_key", "")
    if not key:
        return None
    return OpenAI(api_key=key, base_url="https://api.deepseek.com")


def ask(client, system, user, temperature=0.3, max_tokens=3000):
    r = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return r.choices[0].message.content.strip()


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
    texts = [i["text"] for i in items]
    stats = compute_stats(texts)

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


# ---------------------------------------------------------------- state

ss = st.session_state


def nid():
    ss.counter += 1
    return ss.counter


def make_set():
    return {"id": nid(), "pairs": [nid() for _ in range(3)]}


if "counter" not in ss:
    ss.counter = 0
    ss.reply_sets = [make_set()]
    ss.comment_items = [nid() for _ in range(3)]
    ss.results = {}


def add_set():
    ss.reply_sets.append(make_set())


def remove_set(sid):
    ss.reply_sets = [s for s in ss.reply_sets if s["id"] != sid]


def add_pair(s):
    s["pairs"].append(nid())


def add_comment_item():
    ss.comment_items.append(nid())


def txt(key):
    return (ss.get(key) or "").strip()


def gather_replies():
    items, others, posts = [], [], []
    for s in ss.reply_sets:
        post = txt(f"rp_post_{s['id']}")
        if post:
            posts.append({"text": post, "context": ""})
        for p in s["pairs"]:
            c, r = txt(f"rp_c_{p}"), txt(f"rp_r_{p}")
            if r:
                ctx = (f"Post: {post[:400]}\n" if post else "") + (f"Comment: {c}" if c else "")
                items.append({"text": r, "context": ctx.strip()})
            if c:
                others.append(c)
    return items, others, posts


def gather_comments():
    items = []
    for i in ss.comment_items:
        post, c = txt(f"cm_post_{i}"), txt(f"cm_c_{i}")
        if c:
            items.append({"text": c, "context": f"Post: {post}" if post else ""})
    return items


def run_build(kind, items, others, creator):
    client = get_client()
    if not client:
        st.error("Add your DeepSeek API key first.")
    elif not creator:
        st.error("Type the creator's name at the top first.")
    elif len(items) < MIN_SAMPLES:
        st.error(f"Found {len(items)} usable examples. Need at least {MIN_SAMPLES}, ideally 10+.")
    else:
        with st.spinner(f"Analyzing {len(items)} {kind}..."):
            ss.results[kind] = analyze(client, kind, items, others, creator)


def show_results(kind):
    if kind not in ss.results:
        return
    stats, report, final = ss.results[kind]
    t1, t2, t3 = st.tabs(["Pattern report", "Reusable prompt", "Raw stats"])
    with t1:
        st.markdown(report)
        st.download_button("Download report", report, f"{kind}_report.md", key=f"dl_r_{kind}")
    with t2:
        st.code(final, language="text")
        st.download_button("Download prompt", final, f"{kind}_prompt.txt", key=f"dl_p_{kind}")
    with t3:
        st.code(stats, language="text")


# ---------------------------------------------------------------- UI

with st.sidebar:
    st.header("Settings")
    try:
        has_secret = bool(st.secrets.get("DEEPSEEK_API_KEY", ""))
    except Exception:
        has_secret = False
    if not has_secret:
        st.text_input("DeepSeek API key", type="password", key="manual_key")
    st.caption(f"Model: {MODEL}")

st.title("🔍 Voice Pattern Reverse Engineer")
st.write("Add real examples from one creator. Get the pattern behind their writing and a ready-to-use prompt.")

creator = st.text_input("Creator whose voice you want to learn", key="creator", placeholder="e.g. Cheri").strip()
who = creator or "the creator"

tab_r, tab_c = st.tabs(["Replies (and posts)", "Comments"])

with tab_r:
    st.caption(
        f"Each box = one post by {who}. Add the comments people left and {who}'s replies. "
        "Add as many posts and pairs as you like. Blank boxes are ignored."
    )
    for n, s in enumerate(list(ss.reply_sets), 1):
        with st.expander(f"Post {n}", expanded=(n == len(ss.reply_sets))):
            st.text_area(f"The post (written by {who})", key=f"rp_post_{s['id']}", height=140)
            for p in s["pairs"]:
                a, b = st.columns(2)
                a.text_area("Comment (from someone else)", key=f"rp_c_{p}", height=100)
                b.text_area(f"{who}'s reply", key=f"rp_r_{p}", height=100)
            l, r = st.columns(2)
            l.button("+ Add comment/reply pair", key=f"addpair_{s['id']}", on_click=add_pair, args=(s,))
            r.button("Remove this post", key=f"rm_{s['id']}", on_click=remove_set, args=(s["id"],))
    st.button("+ Add another post", key="add_set", on_click=add_set)

    items, others, posts = gather_replies()
    st.write(f"**Found:** {len(items)} replies, {len(posts)} posts")
    b1, b2 = st.columns(2)
    if b1.button("Build REPLY prompt", type="primary", key="build_replies"):
        run_build("replies", items, others, creator)
    if b2.button("Also analyze how she writes POSTS", key="build_posts"):
        run_build("posts", posts, [], creator)

    for k in ("replies", "posts"):
        if k in ss.results:
            st.subheader(f"Result: {k}")
            show_results(k)

with tab_c:
    st.caption(
        f"Each box = one comment {who} wrote on someone else's post. "
        "Paste the post it was written on (recommended) and the comment."
    )
    for i in ss.comment_items:
        a, b = st.columns(2)
        a.text_area("The post she commented on", key=f"cm_post_{i}", height=110)
        b.text_area(f"{who}'s comment", key=f"cm_c_{i}", height=110)
    st.button("+ Add another comment", key="add_cm", on_click=add_comment_item)

    citems = gather_comments()
    st.write(f"**Found:** {len(citems)} comments")
    if st.button("Build COMMENT prompt", type="primary", key="build_comments"):
        run_build("comments", citems, [], creator)
    if "comments" in ss.results:
        st.subheader("Result: comments")
        show_results("comments")
