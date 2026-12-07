import streamlit as st
from openai import OpenAI

st.set_page_config(page_title="Comment Prompt Builder", page_icon="💬", layout="wide")

MODEL = "deepseek-chat"  # V3: better for writing than deepseek-reasoner

HUMAN_RULES = """HUMANIZING RULES (always apply):
- Write like a real person typing a quick comment, not like an assistant answering.
- React to ONE specific thing in the post. Never summarize the post back to the author.
- Vary length. Some comments are one line, some are three. Never pad.
- No openers like "Great post", "Love this", "This resonates", "Spot on", "Couldn't agree more".
- No em dashes. No bullet points. No hashtags. No "In today's fast-paced world" style filler.
- No tidy wrap-up sentence or moral at the end. Stop when the thought is done.
- Avoid words that sound like AI: delve, leverage, unlock, game-changer, tapestry, navigate, landscape, testament.
- Plain words, contractions, and small imperfections are fine. Slightly casual beats polished.
- Add a short personal angle, opinion, or mild pushback when it fits. Do not invent facts or experiences.
- Do not ask a question at the end unless the voice samples do that often."""

META_PROMPT = """You are an expert voice analyst and prompt engineer.

You will receive real LinkedIn comments written by one person. Study them closely and write the VOICE PROFILE section of a system prompt that makes another AI write new comments in exactly this voice.

Cover, grounded ONLY in what you see in the samples:
1. Typical length and sentence structure
2. How comments usually open and how they end
3. Tone and attitude (warm, dry, blunt, playful, etc.)
4. Punctuation, capitalization, emoji and formatting habits
5. Recurring phrases, word choices, and sentence rhythms
6. Things this person clearly never does
7. How they add value (story, opinion, question, agreement, pushback)

Rules for your output:
- Output only the voice profile as concise bullet points. No intro, no closing remarks.
- Be specific. "Short sentences, often under 8 words, starts with a statement" is good. "Friendly and professional" is useless.
- Do not quote the samples in full. Describe patterns."""


def get_client():
    key = st.secrets.get("DEEPSEEK_API_KEY", "") if hasattr(st, "secrets") else ""
    key = key or st.session_state.get("manual_key", "")
    if not key:
        return None
    return OpenAI(api_key=key, base_url="https://api.deepseek.com")


def ask(client, system, user, temperature=1.0, max_tokens=1500):
    resp = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return resp.choices[0].message.content.strip()


def split_samples(raw):
    parts = [p.strip() for p in raw.split("\n---\n")]
    if len(parts) == 1:
        parts = [p.strip() for p in raw.split("\n\n")]
    return [p for p in parts if p]


with st.sidebar:
    st.header("Settings")
    if not st.secrets.get("DEEPSEEK_API_KEY", ""):
        st.text_input("DeepSeek API key", type="password", key="manual_key")
    st.caption(f"Model: {MODEL}")
    temp = st.slider("Creativity (temperature)", 0.5, 1.5, 1.1, 0.1)
    rules = st.text_area("Humanizing rules (editable)", HUMAN_RULES, height=350)

st.title("💬 Comment Prompt Builder")
st.write("Paste real comments → get a ready-to-use prompt → test it on a post.")

tab1, tab2 = st.tabs(["1. Build prompt", "2. Test prompt"])

with tab1:
    who = st.text_input("Whose voice is this? (optional)", placeholder="e.g. Lee Ann, career coach")
    raw = st.text_area(
        "Paste 8–20 real comments. Separate each with a line containing only ---",
        height=300,
    )
    if st.button("Build prompt", type="primary"):
        client = get_client()
        samples = split_samples(raw)
        if not client:
            st.error("Add your DeepSeek API key first.")
        elif len(samples) < 3:
            st.error("Paste at least 3 comments (8+ is much better).")
        else:
            with st.spinner("Analyzing voice..."):
                numbered = "\n\n".join(f"COMMENT {i+1}:\n{s}" for i, s in enumerate(samples))
                profile = ask(client, META_PROMPT, numbered, temperature=0.4)
            examples = "\n\n".join(f"Example {i+1}:\n{s}" for i, s in enumerate(samples))
            name = who.strip() or "this person"
            final = f"""You write LinkedIn comments as {name}. Your comments must be indistinguishable from the real ones below.

VOICE PROFILE:
{profile}

{rules}

REAL COMMENTS BY {name.upper()} (match this voice, rhythm, and length range; never copy them):
{examples}

OUTPUT: Return only the comment text. No quotes, no labels, no explanation."""
            st.session_state["final_prompt"] = final

    if "final_prompt" in st.session_state:
        st.subheader("Your prompt")
        st.code(st.session_state["final_prompt"], language="text")
        st.download_button("Download prompt", st.session_state["final_prompt"], "voice_prompt.txt")

with tab2:
    if "final_prompt" not in st.session_state:
        st.info("Build a prompt in tab 1 first.")
    else:
        post = st.text_area("Paste a LinkedIn post to comment on", height=200)
        n = st.number_input("How many options?", 1, 5, 3)
        angle = st.text_input("Angle (optional)", placeholder="e.g. mild pushback, share a short story")
        if st.button("Generate comments"):
            client = get_client()
            if not client:
                st.error("Add your DeepSeek API key first.")
            elif not post.strip():
                st.error("Paste a post first.")
            else:
                for i in range(int(n)):
                    with st.spinner(f"Writing option {i+1}..."):
                        user = f"POST:\n{post}\n\nWrite one comment."
                        if angle:
                            user += f" Angle: {angle}."
                        out = ask(client, st.session_state["final_prompt"], user, temperature=temp, max_tokens=300)
                    st.markdown(f"**Option {i+1}**")
                    st.write(out)
