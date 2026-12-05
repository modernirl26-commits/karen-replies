import streamlit as st
import requests

st.set_page_config(page_title="The Chameleon", layout="centered")

# --- 1. LOGIN ---
if "logged_in" not in st.session_state:
    st.session_state.logged_in = False
if not st.session_state.logged_in:
    st.title("🔒 Secure Login")
    pwd = st.text_input("Enter Password", type="password")
    if st.button("Login"):
        if pwd == st.secrets["app_password"]:
            st.session_state.logged_in = True
            st.rerun()
        else:
            st.error("Wrong password")
    st.stop()

# --- 2. THE INTERFACE ---
st.title("🦎 The Chameleon Comment Engine")
st.write("Paste the post. The AI will match the vibe and inject your secret sauce.")

post_text = st.text_area("1. Paste the LinkedIn Post:", height=150)
context_info = st.text_input("2. Context (Optional):", placeholder="e.g., It's her birthday, or He just got laid off")

# The Secret Sauce
st.markdown("---")
secret_sauce = st.text_area("3. Your 'Secret Sauce' (The rule that bypasses the filter):", 
                            value="Add a small human detail like 'honestly' or 'I've been there.' Keep it under 3 sentences.", 
                            height=100)

if st.button("Generate Comment"):
    if not post_text:
        st.warning("Please paste a post first.")
    else:
        with st.spinner("Analyzing Vibe and Injecting Sauce..."):
            headers = {
                "Authorization": f"Bearer {st.secrets['deepseek_api_key']}",
                "Content-Type": "application/json"
            }
            
            system_prompt = f"""
            You are an elite LinkedIn ghostwriter. Your job is to write a comment that sounds 100% human and bypasses AI filters.
            
            STEP 1: VIBE CHECK.
            Read the post. Identify the core emotion. 
            - If it's a birthday/celebration, be warm and hype them up.
            - If it's a layoff/story of struggle, be empathetic and supportive.
            - If it's a B2B/Sales post, be analytical and ask a sharp question.
            - If it's a funny post, be witty and match their energy.
            
            STEP 2: THE SECRET SAUCE.
            You MUST follow this specific rule to bypass the algorithm: 
            "{secret_sauce}"
            
            STEP 3: ANTI-AI SCRUBBING.
            - NO em dashes (—).
            - NO AI words (delve, testament, journey, landscape).
            - NO perfectly balanced sentences.
            - Use lowercase if the context is casual.
            
            Keep it to 1-2 sentences maximum.
            """
            
            user_prompt = f"Post: {post_text}\nContext: {context_info}\nWrite the comment."
            
            payload = {
                "model": "deepseek-reasoner", # Using the smart model for deep reasoning
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                "temperature": 0.7
            }
            
            try:
                res = requests.post("https://api.deepseek.com/chat/completions", json=payload, headers=headers)
                result = res.json()["choices"][0]["message"]["content"]
                
                st.success("Here is your Chameleon Comment:")
                st.code(result.strip(), language="text")
                
                with st.expander("See the AI's thought process"):
                    # deepseek-reasoner shows the thought process
                    thought = res.json()["choices"][0]["message"].get("reasoning_content", "No thoughts visible.")
                    st.write(thought)
                
            except Exception as e:
                st.error(f"Error: {e}")
