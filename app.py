"""RepoPilot AI: Streamlit dashboard."""
import html

import pandas as pd
import streamlit as st

import github_client as gh
from agent import ask_agent, validate_key
from memory_store import MemoryStore
from tools import run_logged

st.set_page_config(page_title="RepoPilot AI", page_icon="🧭", layout="wide")
st.markdown("""<style>
.hero{background:#0d1117;color:#f0f6fc;border:1px solid #30363d;border-radius:8px;padding:20px 24px}
.hero h1{color:#f0f6fc;font-size:1.8rem;padding:0}.hero p{color:#9198a1;margin:6px 0 0}
.bar{display:flex;height:12px;border-radius:6px;overflow:hidden;gap:2px}
.stButton button[kind="primary"]{background:#238636;border-color:#238636;color:#fff}
</style><div class="hero"><h1>RepoPilot AI</h1><p>Ask questions about any public GitHub repository.</p></div>""",
            unsafe_allow_html=True)

state = st.session_state
for name, default in {"repo": None, "messages": [], "activity": []}.items():
    state.setdefault(name, default)


def secret(name: str) -> str:
    try:
        return st.secrets.get(name, "")
    except Exception:
        return ""


def clear_analysis():
    state.update(repo=None, messages=[], activity=[], url="")


key = str(secret("GEMINI_API_KEY")).strip()
store, saved = None, {}
with st.sidebar:
    st.header("Settings")
    if not key:
        st.error("Add GEMINI_API_KEY in the app's Secrets.")
    if st.button("Test Gemini connection", disabled=not key):
        problem = validate_key(key)
        if problem:
            st.error(problem)
        else:
            st.success("Gemini key works.")
    st.button("New Chat", on_click=lambda: state.update(messages=[]), width="stretch")
    st.button("Clear Analysis", on_click=clear_analysis, width="stretch")
    with st.expander("Long-term memory (optional)"):
        uri = st.text_input("MongoDB Atlas URI", type="password") or secret("MONGODB_URI")
        memory_key = st.text_input("Private memory passphrase (12+ characters)", type="password")
        if uri and len(memory_key) >= 12:
            try:
                store = MemoryStore(uri, memory_key)
                saved = store.load()
            except Exception:
                store = None
                st.warning("MongoDB unavailable. The app works without it.")
        if store:
            prefs = st.text_area("Answer preferences", saved.get("preferences", ""), max_chars=500)
            if st.button("Save preferences"):
                try:
                    store.save_preferences(prefs)
                    saved["preferences"] = prefs
                    st.success("Saved.")
                except Exception:
                    st.error("Could not save.")
            for item in reversed(saved.get("repos", [])):
                st.caption(item["name"])


def answer(question: str) -> str | None:
    repo = state.repo
    try:
        with st.spinner("Agent is working. This can take a minute."):
            return ask_agent(key, repo["owner"], repo["repo"], question, state.messages,
                             saved.get("preferences", ""), state.activity)
    except Exception as exc:
        st.error(str(exc).replace(key, "***") if key else str(exc))
        return None


url = st.text_input("GitHub repository URL", placeholder="https://github.com/streamlit/streamlit", key="url")
if st.button("Analyze Repository", type="primary"):
    try:
        owner, name = gh.parse_repo_url(url)
        with st.spinner("Reading GitHub"):
            info = run_logged(state.activity, "Repository Info", "dashboard", gh.repo_info, owner, name)
            langs = run_logged(state.activity, "Language Analyzer", "dashboard", gh.languages, owner, name)
            try:
                text = run_logged(state.activity, "README Reader", "dashboard", gh.readme, owner, name)
            except gh.GitHubError:
                text = ""
        state.repo = {"owner": owner, "repo": name, "info": info, "langs": langs,
                      "readme": text, "summary": None}
        state.messages = []
        if store:
            try:
                store.add_repo(info["name"])
            except Exception:
                st.warning("Could not save to long-term memory.")
        if key:
            state.repo["summary"] = answer(
                "Call all three tools. Then give a short README summary and a technical "
                "explanation: purpose, stack, setup and limits of what you can tell.")
        else:
            st.info("Statistics loaded. Add GEMINI_API_KEY to Secrets and click Analyze again for the AI summary.")
    except gh.GitHubError as exc:
        st.error(str(exc))

repo = state.repo
if repo:
    info, langs = repo["info"], repo["langs"]
    st.subheader(info["name"])
    st.text(info["description"])
    cols = st.columns(4)
    for col, (label, value) in zip(cols, [("Stars", info["stars"]), ("Forks", info["forks"]),
                                          ("Open issues + PRs", info["open_issues_and_prs"]),
                                          ("Owner", info["owner"])]):
        col.metric(label, f"{value:,}" if isinstance(value, int) else value, border=True)

    st.subheader("Languages")
    if langs:
        total = sum(langs.values())
        colors = ["#3572a5", "#f1e05a", "#e34c26", "#3fb950", "#a371f7", "#8b949e"]
        parts = "".join(
            f'<span title="{html.escape(n)}" style="width:{v / total:.2%};background:{colors[i % 6]}"></span>'
            for i, (n, v) in enumerate(langs.items()))
        st.markdown(f'<div class="bar">{parts}</div>', unsafe_allow_html=True)
        df = pd.DataFrame({"Language": list(langs), "Share (%)": [round(v * 100 / total, 1) for v in langs.values()]})
        st.bar_chart(df, x="Language", y="Share (%)", horizontal=True)
    else:
        st.caption("GitHub detected no programming languages.")

    st.subheader("README summary and technical explanation")
    if repo["summary"]:
        st.markdown(repo["summary"])
    else:
        st.caption("No AI summary yet.")
    if repo["readme"]:
        with st.expander("Raw README preview"):
            st.text(repo["readme"][:5000])
    else:
        st.caption("README could not be loaded.")

    st.subheader("Chat")
    for message in state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
    question = st.chat_input("Ask a follow-up question", disabled=not key)
    if question:
        with st.chat_message("user"):
            st.markdown(question)
        reply = answer(question)
        if reply:
            state.messages += [{"role": "user", "content": question},
                               {"role": "assistant", "content": reply}]
            st.rerun()

with st.expander("Agent Activity", expanded=True):
    if state.activity:
        st.dataframe(state.activity[::-1], hide_index=True, width="stretch")
    else:
        st.caption("No tool has run yet.")
