import streamlit as st
import requests

st.set_page_config(page_title="Prompt Alchemist", layout="centered")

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
st.title("🧪 The Prompt Alchemist")
st.write("Paste 20-25 raw comments. The AI will extract the 'Voice DNA' and build a perfect prompt for you.")

comments = st.text_area("Paste the raw comments here (separate them with line breaks):", height=300)

if st.button("Generate Master Prompt"):
    if not comments:
        st.warning("Please paste some comments first.")
    else:
        with st.spinner("Analyzing Voice DNA and building prompt..."):
            headers = {
                "Authorization": f"Bearer {st.secrets['deepseek_api_key']}",
                "Content-Type": "application/json"
            }
            
            system_prompt = """
            You are a world-class Forensic Linguist and Prompt Engineer. 
            The user will give you a list of real human comments written by a specific person.
            
            Your task is to reverse-engineer their "Voice DNA" and write a highly detailed System Prompt that another AI can use to generate NEW comments that sound 99% identical to these examples.

            When creating the System Prompt, you MUST include:
            1. **Tone & Vibe:** (e.g., warm, analytical, sarcastic, professional).
            2. **Sentence Structure:** (e.g., short and punchy, long and flowing, uses fragments).
            3. **Punctuation & Capitalization:** (e.g., uses lowercase, avoids commas, loves exclamation marks).
            4. **Vocabulary:** (List any recurring words, slang, or specific corporate jargon they use).
            5. **Emojis:** (How often, and which ones).
            6. **Anti-AI Rules:** Specific things the AI must NEVER do to sound like this person (e.g., never use the word 'delve', never use em dashes).
            7. **A "Few-Shot" Section:** Copy 3 of the best examples directly into the prompt so the AI has a reference.

            Output ONLY the final prompt text inside a code block so the user can easily copy and paste it. Do not add extra commentary outside the code block.
            """
            
            payload = {
                "model": "deepseek-reasoner", # The smart model is crucial here for deep analysis
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": comments}
                ],
                "temperature": 0.4
            }
            
            try:
                res = requests.post("https://api.deepseek.com/chat/completions", json=payload, headers=headers)
                result = res.json()["choices"][0]["message"]["content"]
                
                st.success("Voice DNA Extracted! Here is your Master Prompt:")
                
                # Display in a code block for easy copying
                st.code(result, language="text")
                
            except Exception as e:
                st.error(f"Error: {e}")
