---
name: run-python-ai-app
description: AI ライティングツール（Streamlit + Gemini）を起動・操作・スクリーンショットする。「アプリを起動して」「動作確認して」「画面を見せて」「スクショを撮って」「フォームを送信して試して」など、run / start / screenshot / test the app を頼まれたとき、または app.py や writing_tools.py の変更を実際の画面で確かめたいときに使う。
---

Streamlit アプリを、ヘッドレス Edge（Playwright）で操作するドライバー `.claude/skills/run-python-ai-app/driver.py` で動かす。ドライバーは Streamlit をポート 8502 で起動し、標準入力のコマンドを順に実行し、最後にサーバーを止める。

パスはすべてリポジトリのルートからの相対パス。環境は Windows + PowerShell（Windows PowerShell 5.1）で確認した。

## Setup

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt playwright
```

Playwright は `requirements.txt` に入っていない（エージェント用の道具なので）。ブラウザは Windows に最初から入っている Edge（`channel="msedge"`）を使うので、`playwright install` は不要。

## Run (agent path)

コマンドをヒアストリングでパイプする。`--dummy-key` を付けると、偽の API キーで起動するので Gemini の料金はかからない。

```powershell
@'
page ブログ記事作成
fill 記事のテーマ | Python 独学のコツ
click 記事を作成
errors
ss 02-blog-error
page 自由チャット
chat こんにちは
errors
ss 03-chat
page 履歴
text
'@ | .\.venv\Scripts\python.exe .claude\skills\run-python-ai-app\driver.py --dummy-key
```

ダミーキーでは、送信後に `生成に失敗しました: 400 INVALID_ARGUMENT ... API key not valid` が `errors` に出るのが正常。フォームの組み立て、送信、スレッド表示、エラー処理までは確認できる。

起動済みのサーバー（例: 人が `streamlit run app.py` した 8501）に繋ぐ場合:

```powershell
"ss attach-8501" | .\.venv\Scripts\python.exe .claude\skills\run-python-ai-app\driver.py --url http://localhost:8501
```

スクリーンショットは `.claude/skills/run-python-ai-app/shots/<名前>.png`、Streamlit のログは `.claude/skills/run-python-ai-app/streamlit.log` に出る。

| コマンド | 動作 |
|---|---|
| `page <表示名の一部>` | サイドバーのページを選ぶ（例: `page 履歴`） |
| `fill <ラベル> \| <値>` | ラベルが完全一致する入力欄に入力する |
| `click <ボタン名>` | ボタンを押す（例: `click 記事を作成`） |
| `chat <文>` | `st.chat_input` に入力して送信する（チャットの発言、ツール結果への修正指示） |
| `wait <文字列>` | その文字列が表示されるまで待つ（最大 120 秒） |
| `ss [名前]` | ページ全体のスクリーンショット |
| `text` | メイン領域のテキストを出力する |
| `errors` | `st.error` などのアラートを出力する |
| `goto [URL]` / `sleep <秒>` | 再読み込み / 待機 |

各コマンドの後、Streamlit の再実行が終わるまで自動で待つ。オプション: `--port`（既定 8502）、`--headed`（ブラウザを表示）。

## API キーなしの場合

`--dummy-key` を付けず `.env` もないと、ツールのページは `サイドバーの「⚙️ 設定」で Gemini API キーを入力してください。` だけを表示し、フォームは描画されない（`get_client()` が `st.stop()` する）。

```powershell
"page ブログ記事作成`ntext" | .\.venv\Scripts\python.exe .claude\skills\run-python-ai-app\driver.py
```

`.env` に本物のキーがあれば `--dummy-key` なしで実際に生成されるが、このスキルを作った時点では本物のキーでの生成は未確認。

## Run (human path)

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py   # -> http://localhost:8501 がブラウザで開く。Ctrl+C で停止
```

## Gotchas

- **PowerShell のパイプは先頭に BOM を付ける**: 1 行目が `﻿ss` になり「不明なコマンド」になる。ドライバーは標準入力を `utf-8-sig` で読んで回避している。
- **Streamlit 1.64 の実行中表示**: 「Running...」の文字は出ず、右上に実行中アイコン（`stStatusWidgetRunningIcon`）と「Stop」が出る。アイコンはクリックから少し遅れて出るため、すぐ「消えた」と判定すると生成の途中で次のコマンドに進む。ドライバーはアイコンが 1.5 秒続けて消えるまで待つ。
- **ダミーキーは `.env` より優先される**: `load_dotenv()` は既にある環境変数を上書きしないため、`--dummy-key` を付ければ `.env` に本物のキーがあっても API は呼ばれない。
- **ラベルは完全一致**: `fill SEO キーワード（カンマ区切り・任意） | ...` のように全角括弧まで正確に書く。
- **生成に失敗した直後もユーザーの発言は画面に残る**: `render_thread` はスレッドからは取り除くが、その回の描画には残る。次の操作で消える。

## Troubleshooting

- **`不明なコマンド: ﻿ss`**: 古いドライバーで BOM を読んでいる。現在の `driver.py` を使う。
- **`errors` が `なし` なのにスクリーンショットにはエラーがある**: 待機が早く終わっている。`wait 生成に失敗` を挟むか、`settle()` の待ち時間を延ばす。
