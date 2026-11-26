"""AI ライティングツール（Streamlit + Gemini API）。

起動: streamlit run app.py
"""

from __future__ import annotations

import os
from datetime import datetime

import streamlit as st
from dotenv import load_dotenv
from google import genai

from gemini_client import GeminiClient
from writing_tools import BASE_SYSTEM, TOOLS

load_dotenv()

st.set_page_config(page_title="AI ライティングツール", page_icon="✍️", layout="wide")

FALLBACK_MODELS = ["gemini-3.8-flash", "gemini-3.8-pro", "gemini-3.8-flash-lite"]
CHAT_KEY = "chat"
HISTORY_KEY = "history"
CHAT_SYSTEM = BASE_SYSTEM.replace(
    "前置きや「承知しました」などの余計な挨拶は書かないでください。",
    "文章に関する相談・添削・執筆など、何でも気軽に手伝ってください。",
)

if "threads" not in st.session_state:
    st.session_state.threads = {}  # ツールごとの会話: {tool_key: [{"role", "content"}]}
if "history" not in st.session_state:
    st.session_state.history = []  # このセッションで生成した結果の履歴


@st.cache_data(ttl=3600, show_spinner=False)
def list_models(api_key: str) -> list[str]:
    """API キーで利用できる Gemini モデルの一覧を取得する（失敗時は既定の一覧）。"""
    try:
        client = genai.Client(api_key=api_key)
        names = [
            m.name.removeprefix("models/")
            for m in client.models.list()
            if "generateContent" in (m.supported_actions or [])
            and m.name.removeprefix("models/").startswith("gemini")
        ]
    except Exception:
        return FALLBACK_MODELS
    preferred = [m for m in FALLBACK_MODELS if m in names]
    return preferred + sorted(set(names) - set(preferred), reverse=True) or FALLBACK_MODELS


# ---------------------------------------------------------------- サイドバー

with st.sidebar:
    st.title("✍️ AI ライティング")

    pages = {t.key: f"{t.icon} {t.label}" for t in TOOLS}
    pages[CHAT_KEY] = "💬 自由チャット"
    pages[HISTORY_KEY] = "🕘 履歴"
    page = st.radio("ツール", list(pages), format_func=pages.get, label_visibility="collapsed")

    st.divider()
    with st.expander("⚙️ 設定", expanded=not os.getenv("GEMINI_API_KEY")):
        api_key = st.text_input(
            "Gemini API キー",
            value=os.getenv("GEMINI_API_KEY", ""),
            type="password",
            help=".env に GEMINI_API_KEY を書いておくと自動で読み込まれます。",
        )
        models = list_models(api_key) if api_key else FALLBACK_MODELS
        model = st.selectbox("モデル", models)
        temperature = st.slider(
            "創造性（temperature）", 0.0, 2.0, 0.7, 0.1,
            help="低いほど安定した文章、高いほど多様で独創的な文章になります。",
        )


# ---------------------------------------------------------------- 共通処理


def render_thread(client: GeminiClient, key: str, label: str, system: str, show_first: bool) -> None:
    """ツールの会話スレッドを表示し、未回答なら Gemini で生成、修正指示も受け付ける。"""
    thread: list[dict] = st.session_state.threads.get(key, [])
    if not thread:
        return

    if not show_first:
        st.divider()
        st.subheader("結果")
        with st.expander("送信したプロンプト"):
            st.code(thread[0]["content"], language="markdown")

    for message in thread if show_first else thread[1:]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])

    if thread[-1]["role"] == "user":
        with st.chat_message("assistant"):
            try:
                text = st.write_stream(client.stream_chat(thread, system))
            except Exception as e:
                st.error(f"生成に失敗しました: {e}")
                thread.pop()
                return
        thread.append({"role": "assistant", "content": text})
        st.session_state.history.insert(
            0,
            {"time": datetime.now().strftime("%H:%M:%S"), "tool": label,
             "request": thread[-2]["content"], "result": text},
        )

    result = thread[-1]["content"]
    if not show_first:
        c1, c2 = st.columns([1, 1])
        c1.download_button(
            "📥 Markdown で保存", result,
            file_name=f"{key}_{datetime.now():%Y%m%d_%H%M%S}.md", mime="text/markdown",
        )
        if c2.button("🗑️ 結果をクリア", key=f"{key}_clear"):
            st.session_state.threads.pop(key)
            st.rerun()
        with st.expander("📋 コピー用（右上のアイコンでコピー）"):
            st.code(result, language="markdown")


def get_client() -> GeminiClient:
    if not api_key:
        st.info("サイドバーの「⚙️ 設定」で Gemini API キーを入力してください。")
        st.stop()
    return GeminiClient(api_key=api_key, model=model, temperature=temperature)


# ---------------------------------------------------------------- 各ページ

if page == HISTORY_KEY:
    st.header("🕘 履歴")
    st.caption("このセッションで生成した結果です（ブラウザを再読み込みすると消えます）。")
    if not st.session_state.history:
        st.write("まだ履歴はありません。")
    for i, item in enumerate(st.session_state.history):
        with st.expander(f"{item['time']}　{item['tool']}"):
            st.markdown(item["result"])
            st.download_button("📥 保存", item["result"], file_name=f"result_{i}.md", key=f"hist_{i}")
    if st.session_state.history and st.button("履歴をすべて削除"):
        st.session_state.history = []
        st.rerun()

elif page == CHAT_KEY:
    st.header("💬 自由チャット")
    st.caption("文章についての相談や、ツールにない依頼を自由にどうぞ。")
    client = get_client()
    if st.session_state.threads.get(CHAT_KEY) and st.button("🧹 会話をリセット"):
        st.session_state.threads.pop(CHAT_KEY)
        st.rerun()
    render_thread(client, CHAT_KEY, "自由チャット", CHAT_SYSTEM, show_first=True)
    if prompt := st.chat_input("メッセージを入力"):
        st.session_state.threads.setdefault(CHAT_KEY, []).append({"role": "user", "content": prompt})
        st.rerun()

else:
    tool = next(t for t in TOOLS if t.key == page)
    st.header(f"{tool.icon} {tool.label}")
    st.caption(tool.description)
    client = get_client()

    if prompt := tool.render():
        st.session_state.threads[tool.key] = [{"role": "user", "content": prompt}]

    render_thread(client, tool.key, tool.label, tool.system, show_first=False)

    if st.session_state.threads.get(tool.key) and (
        follow := st.chat_input("結果への修正指示（例: もっと短く / 3案目をベースに書き直して）")
    ):
        st.session_state.threads[tool.key].append({"role": "user", "content": follow})
        st.rerun()
