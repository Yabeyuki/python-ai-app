# app.py を読み解く：Streamlit × Gemini で作る AI ライティングツールの仕組み

2026-10-04

## はじめに

app.py は、このアプリの「画面と進行役」です。約 180 行で、サイドバー、3 種類のページ、Gemini との会話のやりとりをすべて担当しています。

この記事では app.py を上から順に読みながら、次の 3 点がわかるように解説します。

- Streamlit アプリがどういう順番で動いているか
- 入力した内容がどこに保存され、どのタイミングで Gemini に送られるか
- 新しい機能を足すとき、どこを触ればよいか

Python の基本文法がわかれば読める内容です。Streamlit を使ったことがなくても大丈夫です。

## 全体像：3 つのファイルの役割分担

アプリは 3 つの Python ファイルでできていて、app.py はその真ん中で他の 2 つを呼び出します。

| ファイル | 役割 | app.py から使うもの |
| --- | --- | --- |
| app.py | 画面づくりと全体の進行 | — |
| writing_tools.py | 各ツールの入力フォームとプロンプト作り | `TOOLS`、`BASE_SYSTEM` |
| gemini_client.py | Gemini API への問い合わせ | `GeminiClient` |

先頭の import を見ると、この関係がそのまま書かれています。

```python
from gemini_client import GeminiClient
from writing_tools import BASE_SYSTEM, TOOLS
```

app.py の中身は、上から次の 4 つのブロックに分かれています。

1. 準備：設定の読み込み、定数、`session_state` の初期化、モデル一覧の取得関数（1〜50 行目）
2. サイドバー：ページ選択と設定欄（53〜76 行目）
3. 共通処理：`render_thread` と `get_client`（79〜131 行目）
4. 各ページ：履歴・自由チャット・ツールの振り分け（134 行目〜最後）

## まず知っておきたい Streamlit のルール

Streamlit は、ボタンを押すなど画面で何か操作するたびに、**app.py を上から下まで丸ごと実行し直します**。これが app.py を読み解くいちばんのカギです。

つまり、普通の変数は実行のたびに消えてしまいます。そこで「次の実行にも持ち越したい値」は `st.session_state` という箱に入れます。app.py は最初にこの箱を 2 つ用意します。

```python
if "threads" not in st.session_state:
    st.session_state.threads = {}  # ツールごとの会話
if "history" not in st.session_state:
    st.session_state.history = []  # 生成した結果の履歴
```

`if ... not in` で囲んでいるのは、初回だけ空にするためです。これがないと、操作のたびに会話が消えてしまいます。

- `threads`：ツールごとの会話。`{"ツールの key": [{"role": "user", "content": "..."}, ...]}` の形です。
- `history`：生成した結果の一覧。新しいものが先頭に入ります。

ただし `session_state` はブラウザのタブが開いている間だけのものです。ページを再読み込みすると中身は消えます。

もう 1 つの道具が `st.rerun()` です。これを呼ぶと、その場で実行を打ち切って最初からやり直します。後で出てくる「メッセージを追加して rerun」という書き方は、この仕組みを使っています。

## サイドバー：ページ選択と設定

サイドバーは `with st.sidebar:` の中に書かれています。ここで決まる `page`、`api_key`、`model`、`temperature` の 4 つの変数を、後半の処理がすべて使います。

### ページ選択

```python
pages = {t.key: f"{t.icon} {t.label}" for t in TOOLS}
pages[CHAT_KEY] = "💬 自由チャット"
pages[HISTORY_KEY] = "🕘 履歴"
page = st.radio("ツール", list(pages), format_func=pages.get, ...)
```

`TOOLS` の各ツールに「自由チャット」と「履歴」を足して、ラジオボタンにしています。ポイントは `format_func` です。画面には「アイコン＋名前」を出しつつ、`page` には絵文字のない key（例：`"chat"`）が入ります。そのため、後の振り分けで表示名に振り回されません。

### API キー

`.env` に `GEMINI_API_KEY` があれば、先頭の `load_dotenv()` で読み込まれ、入力欄の初期値になります。「⚙️ 設定」の expander は `expanded=not os.getenv("GEMINI_API_KEY")` なので、キーが未設定のときだけ最初から開いています。

### モデル一覧

モデルの選択肢は、`list_models(api_key)` が API から取得します。この関数には 3 つの工夫があります。

1. `@st.cache_data(ttl=3600)`：結果を 1 時間覚えておきます。画面を操作するたびに再実行されるので、これがないと毎回 API を呼んでしまいます。
2. 絞り込み：名前が `gemini` で始まり、文章生成（`generateContent`）に対応したモデルだけを残します。
3. 並べ替えと保険：`FALLBACK_MODELS` にあるおすすめモデルを先頭に、残りを新しい順に並べます。取得に失敗したときや結果が空のときは、`FALLBACK_MODELS` をそのまま返します。

### temperature

0.0〜2.0 を 0.1 刻みで選べるスライダーで、初期値は 0.7 です。低いほど安定した文章、高いほど変化のある文章になります。

## ページの振り分け：3 種類のページ

ファイルの最後は、`page` の値による `if / elif / else` の 3 分岐です。

| `page` の値 | 表示されるページ | Gemini を使うか |
| --- | --- | --- |
| `"history"` | 履歴 | 使わない |
| `"chat"` | 自由チャット | 使う |
| それ以外（各ツールの key） | ツールのページ | 使う |

Gemini を使う 2 つのページは、最初に `get_client()` を呼びます。

```python
def get_client() -> GeminiClient:
    if not api_key:
        st.info("サイドバーの「⚙️ 設定」で Gemini API キーを入力してください。")
        st.stop()
    return GeminiClient(api_key=api_key, model=model, temperature=temperature)
```

API キーが空なら案内を出して `st.stop()` し、それより下は描画しません。キーがあれば、サイドバーで選んだモデルと temperature で `GeminiClient` を作ります。

### 自由チャットのページ

```python
render_thread(client, CHAT_KEY, "自由チャット", CHAT_SYSTEM, show_first=True)
if prompt := st.chat_input("メッセージを入力"):
    st.session_state.threads.setdefault(CHAT_KEY, []).append({"role": "user", "content": prompt})
    st.rerun()
```

入力されたメッセージを会話の末尾に足して、すぐ `st.rerun()` します。実際の応答の生成は、やり直した実行の中で `render_thread` が行います。「🧹 会話をリセット」ボタンは、`threads` から `"chat"` を取り除くだけです。

### ツールのページ

```python
tool = next(t for t in TOOLS if t.key == page)
...
if prompt := tool.render():
    st.session_state.threads[tool.key] = [{"role": "user", "content": prompt}]

render_thread(client, tool.key, tool.label, tool.system, show_first=False)
```

`tool.render()` は writing_tools.py 側で入力フォームを描き、送信されたときだけプロンプト文字列を返します（それ以外は `None`）。プロンプトが返ってきたら、そのツールの会話を **`[そのプロンプト]` だけで上書き** します。新しく送信すると、前の結果や修正のやりとりはリセットされます。

結果が出たあとは、画面下に「結果への修正指示」の入力欄が出ます。ここに書いた内容は会話の末尾に足され、自由チャットと同じく `st.rerun()` で応答が生成されます。

## 心臓部 render_thread：会話の表示と応答の生成

`render_thread` は、自由チャットとツールのページで共通の「会話を表示し、必要なら Gemini に答えさせる」関数です。引数の `show_first` で、2 つのページの違いを吸収しています。

### 1. 会話を表示する

```python
if not show_first:
    st.subheader("結果")
    with st.expander("送信したプロンプト"):
        st.code(thread[0]["content"], language="markdown")

for message in thread if show_first else thread[1:]:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])
```

ツールのページ（`show_first=False`）では、最初のメッセージはフォームから組み立てた長いプロンプトです。チャット欄に出すと読みにくいので、「送信したプロンプト」の expander にしまい、2 件目以降だけを表示します。

### 2. 最後が user なら応答を生成する

```python
if thread[-1]["role"] == "user":
    with st.chat_message("assistant"):
        try:
            text = st.write_stream(client.stream_chat(thread, system))
        except Exception as e:
            st.error(f"生成に失敗しました: {e}")
            thread.pop()
            return
    thread.append({"role": "assistant", "content": text})
    st.session_state.history.insert(0, {...})
```

ここがアプリの心臓部です。

- **生成するかどうかは「最後のメッセージが user か」だけで決まります。** 送信や修正指示のあと、まだ答えていない状態だけが対象です。
- `st.write_stream` は、Gemini から少しずつ届く文章をその場で画面に流し込みます。終わると全文を返すので、それを `assistant` として会話に追加します。
- 同時に `history` の先頭に、時刻・ツール名・依頼・結果を記録します。
- 失敗したら、最後の user メッセージを `pop()` で取り除きます。残したままだと、次に画面を操作したときにまた生成しようとして、同じエラーが繰り返されるからです。

### 3. 結果を保存・コピーできるようにする

ツールのページでは、最後の応答の下に次の 3 つが並びます。

- 「📥 Markdown で保存」：`ツールのkey_日時.md` という名前でダウンロード
- 「🗑️ 結果をクリア」：そのツールの会話を消して rerun
- 「📋 コピー用」：`st.code` で表示し、右上のアイコンでコピー

### 1 回の送信で起きること

ツールのページで「生成」ボタンを押したときの流れを、実行の回ごとにまとめます。

1. **1 回目の実行**：`tool.render()` がプロンプトを返す → 会話を `[user]` で上書き → `render_thread` が「最後が user」を見て Gemini を呼ぶ → 応答を表示して `assistant` を追加、履歴にも記録。
2. **修正指示を送信**：`st.chat_input` の内容を user として追加 → `st.rerun()`。
3. **2 回目の実行**：`render_thread` が再び「最後が user」を見て応答を生成する。

「入力を受け取る処理」と「応答を生成する処理」を分け、`session_state` と `st.rerun()` でつないでいるのがこの設計の要です。

## 履歴ページと細かい工夫

### 履歴ページ

`history` の各項目を「時刻　ツール名」の expander で並べ、中に結果とダウンロードボタンを置いています。`key=f"hist_{i}"` のようにボタンごとに別の key を付けているのは、Streamlit では同じ種類のウィジェットが複数あると key で区別する必要があるためです。最後の「履歴をすべて削除」は、リストを空にして rerun します。

### CHAT_SYSTEM の作り方（注意点）

```python
CHAT_SYSTEM = BASE_SYSTEM.replace(
    "前置きや「承知しました」などの余計な挨拶は書かないでください。",
    "文章に関する相談・添削・執筆など、何でも気軽に手伝ってください。",
)
```

自由チャット用のシステムプロンプトは、ツール共通の `BASE_SYSTEM` の 1 文を置き換えて作っています。ツールでは結果だけを返してほしい一方、チャットではもう少し気軽に話してほしいからです。

ただし `str.replace` は、元の文が見つからなくてもエラーになりません。writing_tools.py の `BASE_SYSTEM` でこの文を少しでも書き換えると、置き換えが**黙って効かなくなります**。

### そのほかの小さな工夫

- `st.set_page_config(..., layout="wide")`：画面を横いっぱいに使います。
- `if prompt := ...:`：代入と判定を 1 行で書く「セイウチ演算子」です。入力があったときだけ中の処理を実行します。
- 結果をクリアするボタンの key は `f"{key}_clear"` です。ツールごとに key が変わるので、ページを切り替えても衝突しません。

## まとめ

app.py の動きは、次の 3 点に集約できます。

- 操作のたびに app.py 全体が再実行され、残したい値は `st.session_state` の `threads` と `history` に置く。
- 入力は「会話の末尾に user を足す」だけにして、生成は `render_thread` が「最後が user なら答える」というルールで行う。
- サイドバーで選んだ `page` によって、履歴・自由チャット・ツールの 3 種類に振り分ける。

改造するときのヒントです。

- **ツールを増やす**：app.py は触らなくて大丈夫です。writing_tools.py に `render_xxx()` を書いて `TOOLS` に 1 行足せば、サイドバーに表示されます。key は他と重複させず、`"chat"` と `"history"` も避けてください。
- **生成の流れを変える**：`render_thread` を見ます。ストリーミング、エラー処理、履歴への記録はすべてここにあります。
- **設定項目を増やす**：サイドバーの「⚙️ 設定」に入力欄を足し、`get_client()` で `GeminiClient` に渡します。
