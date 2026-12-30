"""RepoNavigator AI: Streamlit dashboard."""
import html
import re
from uuid import uuid4

import pandas as pd
import streamlit as st

import github_client as gh
from agent import ask_agent, validate_key
from memory_store import MemoryStore
from tools import run_logged

st.set_page_config(page_title="RepoNavigator AI", page_icon="🧭", layout="wide")
st.markdown("""<style>
.hero{background:#004953;border-bottom:5px solid #f28500;border-radius:8px;padding:20px 24px}
.hero h1{color:#faf7f0;font-size:1.8rem;padding:0}.hero p{color:#ffb45c;margin:6px 0 0}
.bar{display:flex;height:12px;border-radius:6px;overflow:hidden;gap:2px}
.stButton button[kind="primary"]{background:#f28500;border-color:#f28500;color:#002b31}
[data-testid="stSidebarHeader"]{height:2.5rem;padding:.25rem .5rem;margin:0}
[data-testid="stSidebarUserContent"]{padding-top:0}
[data-testid="stSidebar"] [data-testid="stButton"] button, [data-testid="stPopoverBody"] button{justify-content:flex-start;text-align:left}
[data-testid="stSidebar"] button div, [data-testid="stPopoverBody"] button div{justify-content:flex-start}
[data-testid="stSidebar"] [class*="st-key-open_"] p{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;max-width:11rem}
.st-key-search [data-baseweb="input"], .st-key-search [data-baseweb="base-input"], .st-key-search input{background:transparent;border-color:transparent}
[data-testid="stSidebar"] [data-testid="stPopover"] button [data-testid="stIconMaterial"]{display:none}
[data-testid="stPopoverBody"]{background:#004953;min-width:12rem;padding:.4rem .75rem}
[data-testid="stPopoverBody"] [data-testid="stVerticalBlock"]{gap:.1rem}
[data-testid="stPopoverBody"] button{min-height:2rem;padding:.2rem 0}
[data-testid="stPopoverBody"] button :is(p,span){color:#faf7f0!important}
[data-testid="stPopoverBody"] [class*="st-key-del_"] button :is(p,span){color:#ff9b8f!important}
[data-testid="stPopoverBody"] hr{margin:.3rem 0;border-color:#5f8f8b}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"]){flex-direction:row-reverse;width:fit-content;max-width:75%;margin-left:auto}
[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarAssistant"]){width:fit-content;max-width:85%;margin-right:auto}
</style><div class="hero"><h1>RepoNavigator AI</h1><p>Your AI-Powered code navigator</p></div>""",
            unsafe_allow_html=True)

state = st.session_state
for name, default in {"repo": None, "messages": [], "activity": [], "chats": {}, "current": None, "renaming": None,
                      "show_search": False, "show_analyze": False}.items():
    state.setdefault(name, default)


def secret(name: str) -> str:
    try:
        return st.secrets.get(name, "")
    except Exception:
        return ""


def new_chat():
    state.update(current=None, repo=None, messages=[], url="")


def clear_analysis():
    new_chat()
    state.activity = []


def open_chat(cid):
    chat = state.chats[cid]
    repo = chat["repo"]
    state.update(current=cid, repo=repo, messages=chat["messages"],
                 url=f"https://github.com/{repo['owner']}/{repo['repo']}" if repo else "")


def toggle_pin(cid):
    state.chats[cid]["pinned"] = not state.chats[cid]["pinned"]


def start_rename(cid):
    state.renaming = cid


def finish_rename(cid):
    title = state[f"name_{cid}"].strip()
    if title:
        state.chats[cid]["title"] = title
    state.renaming = None


def delete_chat(cid):
    state.chats.pop(cid, None)
    if state.current == cid:
        new_chat()


def toggle(name):
    state[name] = not state[name]


def chat_row(cid, chat):
    if state.renaming == cid:
        st.text_input("New name (press Enter)", chat["title"], key=f"name_{cid}",
                      max_chars=60, on_change=finish_rename, args=(cid,))
        return
    left, right = st.columns([5, 1], vertical_alignment="center")
    mark = ":material/radio_button_checked:" if cid == state.current else ":material/radio_button_unchecked:"
    left.button(chat["title"], key=f"open_{cid}", icon=mark, type="tertiary",
                width="stretch", on_click=open_chat, args=(cid,))
    with right.popover("⋯", type="tertiary"):
        st.button("Unpin chat" if chat["pinned"] else "Pin chat", key=f"pin_{cid}", icon=":material/keep:",
                  type="tertiary", width="stretch", on_click=toggle_pin, args=(cid,))
        st.button("Rename", key=f"ren_{cid}", icon=":material/edit:", type="tertiary",
                  width="stretch", on_click=start_rename, args=(cid,))
        st.divider()
        st.button("Delete", key=f"del_{cid}", icon=":material/delete:", type="tertiary",
                  width="stretch", on_click=delete_chat, args=(cid,))


def draw_history(query):
    chats = [(c, v) for c, v in reversed(list(state.chats.items())) if query.lower() in v["title"].lower()]
    st.markdown("**Chat history**")
    for heading, pinned in (("Pinned", True), ("Recent", False)):
        group = [(c, v) for c, v in chats if v["pinned"] == pinned]
        if group:
            st.caption(heading)
            for cid, chat in group:
                chat_row(cid, chat)
    if not chats:
        st.caption("No matching chats." if query else "No chats yet.")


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
    st.button("Search", icon=":material/search:", type="tertiary", width="stretch",
              on_click=toggle, args=("show_search",))
    query = ""
    if state.show_search:
        query = st.text_input("Search chats", placeholder="Type a chat name", key="search",
                              label_visibility="collapsed")
    st.button("New chat", icon=":material/add:", type="tertiary", width="stretch", on_click=new_chat)
    st.button("Analyze repo", icon=":material/folder_code:", type="tertiary", width="stretch",
              on_click=toggle, args=("show_analyze",))
    url, analyze = "", False
    if state.show_analyze:
        url = st.text_input("GitHub repository URL", placeholder="https://github.com/owner/repo", key="url")
        analyze = st.button("Analyze Repository", type="primary")
        st.button("Clear Analysis", type="tertiary", on_click=clear_analysis)
    history = st.container()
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
            return ask_agent(key, repo and repo["owner"], repo and repo["repo"], question, state.messages,
                             saved.get("preferences", ""), state.activity)
    except Exception as exc:
        st.error(str(exc).replace(key, "***") if key else str(exc))
        return None


def load_repo(owner: str, name: str) -> dict:
    with st.spinner("Reading GitHub"):
        info = run_logged(state.activity, "Repository Info", "dashboard", gh.repo_info, owner, name)
        langs = run_logged(state.activity, "Language Analyzer", "dashboard", gh.languages, owner, name)
        try:
            text = run_logged(state.activity, "README Reader", "dashboard", gh.readme, owner, name)
        except gh.GitHubError:
            text = ""
    return {"owner": owner, "repo": name, "info": info, "langs": langs, "readme": text, "summary": None}


def save_chat(title: str):
    if state.current is None:
        state.current = uuid4().hex[:8]
        state.chats[state.current] = {"title": title[:40], "pinned": False,
                                      "repo": state.repo, "messages": state.messages}
    else:
        state.chats[state.current]["repo"] = state.repo
    if store and state.repo:
        try:
            store.add_repo(state.repo["info"]["name"])
        except Exception:
            st.warning("Could not save to long-term memory.")


if analyze:
    try:
        owner, name = gh.parse_repo_url(url)
        state.repo = load_repo(owner, name)
        state.messages, state.current = [], None
        save_chat(state.repo["info"]["name"])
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
        colors = ["#004953", "#f28500", "#5f8f8b", "#ffb45c", "#9c4f00", "#b8aea0"]
        parts = "".join(
            f'<span title="{html.escape(n)}" style="width:{v / total:.2%};background:{colors[i % 6]}"></span>'
            for i, (n, v) in enumerate(langs.items()))
        st.markdown(f'<div class="bar">{parts}</div>', unsafe_allow_html=True)
        df = pd.DataFrame({"Language": list(langs), "Share (%)": [round(v * 100 / total, 1) for v in langs.values()]})
        st.bar_chart(df, x="Language", y="Share (%)", horizontal=True, color="#004953")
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

if not state.messages:
    st.caption("Say hello, ask a coding question, or paste a GitHub link.")
for message in state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
question = st.chat_input("Message RepoNavigator", disabled=not key)
if question:
    with st.chat_message("user"):
        st.markdown(question)
    reply, failed = None, False
    link = re.search(r"github\.com/[A-Za-z0-9-]+/[A-Za-z0-9._-]+", question)
    if link:
        try:
            state.repo = load_repo(*gh.parse_repo_url(link[0].rstrip(".")))
        except gh.GitHubError as exc:
            st.error(str(exc))
            failed = True
    if not failed:
        reply = answer(question)
    if reply:
        save_chat(state.repo["info"]["name"] if state.repo else question)
        state.messages += [{"role": "user", "content": question},
                           {"role": "assistant", "content": reply}]
        st.rerun()

with st.expander("Agent Activity", expanded=True):
    if state.activity:
        st.dataframe(state.activity[::-1], hide_index=True, width="stretch")
    else:
        st.caption("No tool has run yet.")

with history:  # drawn last so a new chat appears immediately
    draw_history(query)
