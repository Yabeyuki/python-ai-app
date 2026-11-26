# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## 概要

Python + Streamlit + Gemini API（`google-genai` SDK）で作った個人用の AI ライティングツール。DB・認証はなく、状態はすべて `st.session_state` に置いている（ブラウザを再読み込みすると消える）。UI の文言とプロンプトはすべて日本語。

## コマンド（Windows / PowerShell）

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
copy .env.example .env      # .env に GEMINI_API_KEY を記入（サイドバーからの入力も可）
.\.venv\Scripts\python.exe -m streamlit run app.py
```

テスト・リンター・ビルドの設定はない。

## アーキテクチャ

3 つのファイルで構成される。

- `writing_tools.py`: 各ツールを `WritingTool(key, label, icon, description, system, render)` として定義し、`TOOLS` リストにまとめる。`render()` は `st.form` で入力フォームを描画し、送信されたときだけ Gemini に渡すプロンプト文字列を返す（それ以外は `None`）。入力欄の共通部品は `_source_text`（テキスト入力＋.txt/.md の読み込み）、`_extra`/`_with_extra`（追加の指示）、`_require`（必須項目のチェック）。
- `app.py`: サイドバー（ページ選択、API キー、モデル、temperature）とページの振り分けを担当する。ページは `TOOLS` に「自由チャット」（`CHAT_KEY`）と「履歴」（`HISTORY_KEY`）を加えたもの。
- `gemini_client.py`: `GeminiClient.stream` / `stream_chat` の薄いラッパー。`stream_chat` は `role: "assistant"` を Gemini の `"model"` に変換する。

### 生成の流れ（`app.py` の `render_thread`）

- `st.session_state.threads[key]` に、ツールごとの会話を `[{"role", "content"}]` 形式で保存している。
- `tool.render()` がプロンプトを返すと、そのツールのスレッドを `[user プロンプト]` で**上書き**する（新しく送信するとスレッドがリセットされる）。
- `render_thread` は、最後のメッセージが `user` のときだけ `stream_chat` で応答を生成し、`assistant` として追加したうえで `st.session_state.history` の先頭に記録する。生成に失敗した場合は、最後の user メッセージを取り除く。
- 結果への修正指示は、`st.chat_input` の内容を user メッセージとして追加して `st.rerun()` する。次の実行で上の処理によって応答が生成される。
- ツールのページ（`show_first=False`）では、`thread[0]`（生成したプロンプト）をチャット欄に表示せず、「送信したプロンプト」の expander に表示する。

### 注意点

- 新しいツールを追加するときは、`render_xxx()` を書いて `TOOLS` に 1 行追加すればサイドバーに表示される。`key` はスレッドのキー、フォーム名、ウィジェットの key の接頭辞を兼ねているので、他と重複させず、`"chat"` / `"history"` も使わないこと。
- `CHAT_SYSTEM` は、`BASE_SYSTEM` の「前置きや「承知しました」などの余計な挨拶は書かないでください。」の文を `str.replace` で置き換えて作っている。`BASE_SYSTEM` のこの文を変えると、置き換えが黙って効かなくなる。
- モデル一覧は `list_models` で API から取得し、1 時間キャッシュする（`gemini` で始まり `generateContent` に対応したものだけ）。取得に失敗したときは `FALLBACK_MODELS` を使う。
