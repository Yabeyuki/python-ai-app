"""各ライティングツールの定義。

ツールごとに「入力フォームを描画し、送信されたら Gemini に渡すプロンプトを返す」関数を持つ。
新しいツールを追加するときは、render 関数を書いて TOOLS に WritingTool を追加するだけでよい。
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

import streamlit as st

BASE_SYSTEM = (
    "あなたは日本語のプロのライター兼編集者です。"
    "ユーザーの指示に忠実に、自然で読みやすい文章を作成してください。"
    "出力は Markdown で整形し、前置きや「承知しました」などの余計な挨拶は書かないでください。"
)


@dataclass(frozen=True)
class WritingTool:
    key: str
    label: str
    icon: str
    description: str
    system: str
    render: Callable[[], str | None]


def _extra(key: str) -> str:
    return st.text_area("追加の指示（任意）", key=f"{key}_extra", height=80)


def _with_extra(prompt: str, extra: str) -> str:
    return f"{prompt}\n\n# 追加の指示\n{extra}" if extra.strip() else prompt


def _source_text(key: str, label: str = "対象の文章", height: int = 220) -> str:
    """テキスト入力、またはテキストファイルのアップロードで本文を受け取る。"""
    uploaded = st.file_uploader(
        "テキストファイルから読み込む（任意）", type=["txt", "md"], key=f"{key}_file"
    )
    text = st.text_area(label, key=f"{key}_text", height=height)
    if uploaded is not None:
        file_text = uploaded.getvalue().decode("utf-8", errors="replace")
        text = f"{text}\n\n{file_text}".strip()
    return text


def _require(**fields: str) -> bool:
    missing = [name for name, value in fields.items() if not value.strip()]
    if missing:
        st.warning(f"次の項目を入力してください: {', '.join(missing)}")
        return False
    return True


# ---------------------------------------------------------------- ブログ記事


def render_blog() -> str | None:
    with st.form("blog"):
        theme = st.text_input("記事のテーマ", placeholder="例: 初心者向け Python 学習ロードマップ")
        keywords = st.text_input("SEO キーワード（カンマ区切り・任意）", placeholder="例: Python, 独学, 勉強法")
        c1, c2 = st.columns(2)
        audience = c1.text_input("想定読者", value="初心者")
        tone = c2.selectbox("文体", ["です・ます調（親しみやすい）", "です・ます調（専門的）", "だ・である調", "カジュアル"])
        c3, c4 = st.columns(2)
        length = c3.select_slider("目安の文字数", [1000, 2000, 3000, 5000, 8000], value=3000)
        mode = c4.radio("出力内容", ["構成案のみ", "構成案＋本文"], index=1, horizontal=True)
        extra = _extra("blog")
        submitted = st.form_submit_button("記事を作成", type="primary")

    if not submitted or not _require(テーマ=theme):
        return None

    if mode == "構成案のみ":
        output = (
            "1. タイトル案を5つ\n2. メタディスクリプション（120文字程度）\n"
            "3. 見出し構成（H2/H3）と各見出しで書く内容の要点"
        )
    else:
        output = (
            "1. タイトル案を3つ\n2. メタディスクリプション（120文字程度）\n"
            "3. 本文（リード文 → H2/H3 見出しで構成した本文 → まとめ）"
        )
    prompt = f"""以下の条件でブログ記事を作成してください。

# 条件
- テーマ: {theme}
- SEO キーワード: {keywords or "指定なし"}（自然な形で本文に含める）
- 想定読者: {audience}
- 文体: {tone}
- 目安の文字数: 約{length}文字

# 出力内容
{output}

読者の疑問や悩みに寄り添い、具体例を交えて分かりやすく書いてください。"""
    return _with_extra(prompt, extra)


# ---------------------------------------------------------------- メール


def render_email() -> str | None:
    mode = st.radio("モード", ["受信メールに返信", "新規メールを作成"], horizontal=True)
    with st.form("email"):
        received = ""
        if mode == "受信メールに返信":
            received = st.text_area("受信したメール", height=200)
            points = st.text_area("返信で伝えたいこと（箇条書きでOK）", height=100,
                                  placeholder="例: 日程はOK / 資料は金曜までに送る")
        else:
            points = st.text_area("メールの目的・伝えたいこと", height=140,
                                  placeholder="例: 来週の打ち合わせのお願い。候補日は火・水の午後")
        c1, c2 = st.columns(2)
        relation = c1.selectbox("相手との関係", ["社外（取引先・顧客）", "社内（上司）", "社内（同僚・部下）", "友人・知人"])
        tone = c2.selectbox("トーン", ["丁寧・フォーマル", "標準的なビジネス", "柔らかめ", "カジュアル"])
        c3, c4 = st.columns(2)
        variations = c3.number_input("作成するパターン数", 1, 3, 2)
        sender = c4.text_input("差出人名（署名用・任意）")
        extra = _extra("email")
        submitted = st.form_submit_button("メールを作成", type="primary")

    if not submitted:
        return None
    if mode == "受信メールに返信" and not _require(受信したメール=received):
        return None
    if mode == "新規メールを作成" and not _require(目的=points):
        return None

    task = (
        f"以下の受信メールへの返信メールを作成してください。\n\n# 受信メール\n{received}\n\n"
        f"# 返信で伝えたいこと\n{points or '受信内容に対して適切に返答する'}"
        if mode == "受信メールに返信"
        else f"以下の目的のメールを新規に作成してください。\n\n# 目的・伝えたいこと\n{points}"
    )
    prompt = f"""{task}

# 条件
- 相手との関係: {relation}
- トーン: {tone}
- 差出人名: {sender or "（署名は [氏名] としてください）"}
- {variations}パターン作成し、それぞれ「件名」と「本文」を出力する
- パターンごとにニュアンスの違い（例: 簡潔版／丁寧版）を一言添える"""
    return _with_extra(prompt, extra)


# ---------------------------------------------------------------- 要約


def render_summary() -> str | None:
    with st.form("summary"):
        text = _source_text("summary", "要約したい文章", height=260)
        c1, c2 = st.columns(2)
        style = c1.selectbox("形式", ["箇条書き", "段落（文章）", "3行まとめ", "要点＋詳細（見出し付き）", "表形式"])
        length = c2.select_slider("要約の長さ", ["とても短く", "短め", "標準", "詳しめ"], value="標準")
        focus = st.text_input("特に注目してほしい観点（任意）", placeholder="例: 結論と次のアクション")
        extra = _extra("summary")
        submitted = st.form_submit_button("要約する", type="primary")

    if not submitted or not _require(文章=text):
        return None
    prompt = f"""以下の文章を要約してください。

# 条件
- 形式: {style}
- 長さ: {length}
- 注目する観点: {focus or "全体の要点"}
- 原文にない情報は加えない
- 最後に「一言でいうと」を1文で添える

# 文章
{text}"""
    return _with_extra(prompt, extra)


# ---------------------------------------------------------------- 校正・推敲


def render_proofread() -> str | None:
    with st.form("proofread"):
        text = _source_text("proofread", "校正したい文章")
        checks = st.multiselect(
            "チェック項目",
            ["誤字脱字", "文法・助詞の誤り", "表記ゆれ", "冗長な表現", "読みやすさ（文の長さ・語順）", "敬語の誤り", "論理の飛躍"],
            default=["誤字脱字", "文法・助詞の誤り", "表記ゆれ", "冗長な表現"],
        )
        level = st.radio("修正の度合い", ["最小限（誤りのみ）", "標準", "積極的に推敲"], index=1, horizontal=True)
        extra = _extra("proofread")
        submitted = st.form_submit_button("校正する", type="primary")

    if not submitted or not _require(文章=text):
        return None
    prompt = f"""以下の文章を校正・推敲してください。

# 条件
- チェック項目: {", ".join(checks) or "全般"}
- 修正の度合い: {level}
- 元の文意・文体はできるだけ保つ

# 出力形式
## 修正後の文章
（全文）

## 修正箇所
| 修正前 | 修正後 | 理由 |
（表で列挙）

## 総評
（文章全体へのアドバイスを2〜3行）

# 文章
{text}"""
    return _with_extra(prompt, extra)


# ---------------------------------------------------------------- リライト


def render_rewrite() -> str | None:
    with st.form("rewrite"):
        text = _source_text("rewrite", "リライトしたい文章")
        c1, c2 = st.columns(2)
        style = c1.selectbox(
            "変換後のスタイル",
            ["ビジネス向け（フォーマル）", "丁寧で柔らかい", "カジュアル・親しみやすい", "簡潔・要点重視",
             "説得力を高める", "小学生にも分かるように", "ストーリー調"],
        )
        length = c2.radio("長さ", ["ほぼ同じ", "短く", "長く"], horizontal=True)
        variations = st.number_input("パターン数", 1, 3, 1)
        extra = _extra("rewrite")
        submitted = st.form_submit_button("リライトする", type="primary")

    if not submitted or not _require(文章=text):
        return None
    prompt = f"""以下の文章をリライトしてください。

# 条件
- スタイル: {style}
- 長さ: 元の文章と比べて{length}
- {variations}パターン作成する
- 元の文章の意味・事実関係は変えない

# 文章
{text}"""
    return _with_extra(prompt, extra)


# ---------------------------------------------------------------- 翻訳


def render_translate() -> str | None:
    with st.form("translate"):
        text = _source_text("translate", "翻訳したい文章")
        c1, c2 = st.columns(2)
        target = c1.selectbox("翻訳先の言語", ["英語", "日本語", "中国語（簡体字）", "韓国語", "スペイン語", "フランス語", "ドイツ語"])
        style = c2.selectbox("訳し方", ["自然な意訳", "原文に忠実な直訳", "ビジネス文書向け", "カジュアルな会話調"])
        explain = st.checkbox("重要な表現の解説を付ける")
        extra = _extra("translate")
        submitted = st.form_submit_button("翻訳する", type="primary")

    if not submitted or not _require(文章=text):
        return None
    prompt = f"""以下の文章を{target}に翻訳してください。

# 条件
- 訳し方: {style}
{"- 翻訳の後に、ニュアンスが難しい表現や重要な語句の解説を日本語で箇条書きで付ける" if explain else "- 訳文のみを出力する"}

# 文章
{text}"""
    return _with_extra(prompt, extra)


# ---------------------------------------------------------------- SNS 投稿


def render_sns() -> str | None:
    with st.form("sns"):
        content = st.text_area("投稿したい内容", height=150, placeholder="例: 新しいブログ記事を公開した。テーマは〜")
        c1, c2 = st.columns(2)
        platform = c1.selectbox("プラットフォーム", ["X (Twitter)", "Instagram", "Threads", "Facebook", "LinkedIn", "note の紹介文"])
        variations = c2.number_input("案の数", 1, 5, 3)
        c3, c4 = st.columns(2)
        hashtags = c3.checkbox("ハッシュタグを付ける", value=True)
        emoji = c4.checkbox("絵文字を使う", value=True)
        extra = _extra("sns")
        submitted = st.form_submit_button("投稿文を作成", type="primary")

    if not submitted or not _require(内容=content):
        return None
    prompt = f"""以下の内容で {platform} 向けの投稿文を{variations}案作成してください。

# 条件
- プラットフォームの文字数制限や文化に合わせる（X は140字以内を目安）
- ハッシュタグ: {"付ける（3〜5個）" if hashtags else "付けない"}
- 絵文字: {"適度に使う" if emoji else "使わない"}
- 各案の狙い（共感型・情報型など）を一言添える

# 内容
{content}"""
    return _with_extra(prompt, extra)


# ---------------------------------------------------------------- タイトル・キャッチコピー


def render_headline() -> str | None:
    with st.form("headline"):
        content = st.text_area("内容・商品・記事の概要", height=150)
        c1, c2 = st.columns(2)
        purpose = c1.selectbox(
            "用途",
            ["ブログ記事タイトル", "キャッチコピー", "メールの件名", "YouTube 動画タイトル", "プレゼン資料タイトル", "商品名・ネーミング"],
        )
        variations = c2.slider("案の数", 3, 20, 10)
        extra = _extra("headline")
        submitted = st.form_submit_button("案を出す", type="primary")

    if not submitted or not _require(内容=content):
        return None
    prompt = f"""以下の内容について「{purpose}」の案を{variations}個考えてください。

# 条件
- 切り口（数字を使う・疑問形・ベネフィット訴求・意外性など）をバラエティ豊かにする
- 番号付きリストで出力し、各案に切り口を（ ）で添える
- 最後に、おすすめの3案とその理由を書く

# 内容
{content}"""
    return _with_extra(prompt, extra)


# ---------------------------------------------------------------- アイデア出し


def render_ideas() -> str | None:
    with st.form("ideas"):
        theme = st.text_input("テーマ・ジャンル", placeholder="例: 30代会社員向けの節約ブログ")
        c1, c2 = st.columns(2)
        kind = c1.selectbox("欲しいアイデア", ["記事・コンテンツのネタ", "企画のアイデア", "文章の切り口・構成", "シリーズ企画"])
        variations = c2.slider("アイデアの数", 5, 30, 10)
        extra = _extra("ideas")
        submitted = st.form_submit_button("アイデアを出す", type="primary")

    if not submitted or not _require(テーマ=theme):
        return None
    prompt = f"""「{theme}」について、{kind}を{variations}個提案してください。

# 出力形式
番号付きリストで、各アイデアに「タイトル」「概要（1〜2文）」「想定読者のニーズ」を書く。
定番のものと意外性のあるものをバランスよく混ぜる。"""
    return _with_extra(prompt, extra)


# ---------------------------------------------------------------- 議事録・メモ整形


def render_minutes() -> str | None:
    with st.form("minutes"):
        text = _source_text("minutes", "会議メモ・走り書き・文字起こし", height=260)
        style = st.radio("整形の形式", ["議事録", "日報・報告書", "ToDo リスト", "読みやすいメモ"], horizontal=True)
        extra = _extra("minutes")
        submitted = st.form_submit_button("整形する", type="primary")

    if not submitted or not _require(メモ=text):
        return None
    formats = {
        "議事録": "## 概要\n## 決定事項\n## 議論の内容\n## ToDo（担当者・期限）\n## 次回までの課題",
        "日報・報告書": "## 本日の業務\n## 成果\n## 課題・気づき\n## 明日の予定",
        "ToDo リスト": "- [ ] 形式のチェックリスト（優先度・担当・期限が分かれば併記）",
        "読みやすいメモ": "見出しと箇条書きで論点ごとに整理したメモ",
    }
    prompt = f"""以下のメモを「{style}」の形式に整形してください。

# 出力形式
{formats[style]}

# 条件
- メモにない事実は作らない。不明な点は「（要確認）」と書く
- 話し言葉やフィラーは取り除き、簡潔な書き言葉にする

# メモ
{text}"""
    return _with_extra(prompt, extra)


TOOLS: list[WritingTool] = [
    WritingTool("blog", "ブログ記事作成", "📝", "テーマから構成案・本文まで作成します。", BASE_SYSTEM + "SEO とブログ執筆に精通しています。", render_blog),
    WritingTool("email", "メール作成・返信", "✉️", "受信メールへの返信や新規メールの文面を考えます。", BASE_SYSTEM + "ビジネスメールのマナーに精通しています。", render_email),
    WritingTool("summary", "文章要約", "📚", "長い文章を指定の形式で要約します。", BASE_SYSTEM, render_summary),
    WritingTool("proofread", "校正・推敲", "🔍", "誤字脱字や読みにくい箇所をチェックして修正します。", BASE_SYSTEM + "校正者として正確さを重視します。", render_proofread),
    WritingTool("rewrite", "リライト・トーン変換", "🔄", "文章を別のスタイルや長さに書き換えます。", BASE_SYSTEM, render_rewrite),
    WritingTool("translate", "翻訳", "🌐", "自然な訳文を作成します。", BASE_SYSTEM + "多言語に精通した翻訳者です。", render_translate),
    WritingTool("sns", "SNS 投稿作成", "📣", "各 SNS に合わせた投稿文を作成します。", BASE_SYSTEM + "SNS マーケティングに精通しています。", render_sns),
    WritingTool("headline", "タイトル・キャッチコピー", "💡", "タイトルや件名、キャッチコピーの案を大量に出します。", BASE_SYSTEM + "コピーライターとしての経験が豊富です。", render_headline),
    WritingTool("ideas", "ネタ・アイデア出し", "🧠", "記事や企画のネタを提案します。", BASE_SYSTEM + "発想力豊かな編集者です。", render_ideas),
    WritingTool("minutes", "議事録・メモ整形", "🗒️", "走り書きのメモを議事録や日報に整えます。", BASE_SYSTEM, render_minutes),
]
