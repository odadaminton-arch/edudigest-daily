import json
import os
import time
from datetime import datetime, timezone, timedelta
import requests
from google import genai
from google.genai import types

# ==========================================
# 設定（好みに合わせて変更できます）
# ==========================================
ARTICLES_FILE = "articles.json"
MAX_NEW_ARTICLES = 5          # 1日に追加する新着記事の数
MAX_TOTAL_ARTICLES = 100      # サイトに保持する最大記事数
SEARCH_KEYWORD = "education"  # 論文の検索キーワード（例: "elementary education", "educational technology" 等）
MODEL_NAME = "gemini-2.5-flash"

# Gemini APIクライアントの初期化（環境変数 GEMINI_API_KEY を自動読み込み）
client = genai.Client()


def reconstruct_abstract(inverted_index: dict) -> str:
    """OpenAlexの転置インデックス形式の抄録を通常の英文に復元する"""
    if not inverted_index:
        return ""
    words = []
    for word, positions in inverted_index.items():
        for pos in positions:
            words.append((pos, word))
    words.sort(key=lambda x: x[0])
    return " ".join(w for _, w in words)


def fetch_recent_papers(existing_urls: set, limit: int = 5) -> list:
    """OpenAlex APIから抄録付きの最新教育系論文を取得する"""
    url = "https://api.openalex.org/works"
    params = {
        "filter": f"title_and_abstract.search:{SEARCH_KEYWORD},has_abstract:true",
        "sort": "publication_date:desc",
        "per-page": 30,  # 重複や抄録が短い論文を除外できるよう多めに取得
    }
    headers = {
        "User-Agent": "EduDigestDaily/1.0 (mailto:example@example.com)"
    }
    res = requests.get(url, params=params, headers=headers, timeout=30)
    res.raise_for_status()
    data = res.json()

    papers = []
    for item in data.get("results", []):
        source_url = item.get("doi") or item.get("id")
        if not source_url or source_url in existing_urls:
            continue

        title = item.get("title")
        abstract = reconstruct_abstract(item.get("abstract_inverted_index"))
        if not title or len(abstract) < 120:
            continue

        authors = [
            a["author"]["display_name"]
            for a in item.get("authorships", [])[:3]
            if a.get("author", {}).get("display_name")
        ]

        papers.append({
            "original_title": title.strip(),
            "authors": ", ".join(authors) if authors else "著者不明",
            "publication_date": item.get("publication_date", ""),
            "source_url": source_url,
            "abstract": abstract[:4000],
        })

        if len(papers) >= limit:
            break

    return papers


def summarize_paper_to_article(paper: dict) -> dict:
    """Gemini APIで論文を約1,000字の日本語Web記事に変換する"""
    prompt = f"""あなたは教育専門Webメディアの編集者です。
以下の学術論文の情報をもとに、日本の教育関係者や保護者が読んで役立つWeb記事を日本語で作成してください。

【論文情報】
タイトル: {paper['original_title']}
著者: {paper['authors']}
公開日: {paper['publication_date']}
抄録: {paper['abstract']}

【出力条件】
以下のキーを持つJSON形式のみで出力してください。
- title: 読者が興味を持つ分かりやすい日本語タイトル（35字以内）
- category: 次の中から最も適切なものを1つだけ選択（"探究・学習法", "ICT・AI教育", "評価・カリキュラム", "学級経営・心理", "教育政策・その他"）
- lead: 記事の要点をまとめたリード文（90〜120字程度）
- body: 全体で約1,000字の日本語本文。必ず以下の4つの見出し（###）を含め、見出しの後は改行して分かりやすい「です・ます調」で記述すること。
  ### 研究の背景と目的
  ### 主な発見・結果
  ### 教育現場への示唆
  ### まとめ
"""

    response = client.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            temperature=0.4,
        ),
    )

    result = json.loads(response.text)
    valid_categories = {
        "探究・学習法",
        "ICT・AI教育",
        "評価・カリキュラム",
        "学級経営・心理",
        "教育政策・その他",
    }
    category = result.get("category", "教育政策・その他")
    if category not in valid_categories:
        category = "教育政策・その他"

    jst = timezone(timedelta(hours=9))
    today_str = datetime.now(jst).strftime("%Y-%m-%d")

    return {
        "id": f"art-{int(time.time() * 1000)}",
        "date": today_str,
        "title": result["title"].strip(),
        "category": category,
        "lead": result["lead"].strip(),
        "body": result["body"].strip(),
        "original_title": paper["original_title"],
        "authors": paper["authors"],
        "publication_date": paper["publication_date"],
        "source_url": paper["source_url"],
    }


def main():
    if os.path.exists(ARTICLES_FILE):
        with open(ARTICLES_FILE, "r", encoding="utf-8") as f:
            articles = json.load(f)
    else:
        articles = []

    existing_urls = {a.get("source_url") for a in articles if a.get("source_url")}
    papers = fetch_recent_papers(existing_urls, limit=MAX_NEW_ARTICLES)
    print(f"取得した新着論文: {len(papers)}件")

    new_articles = []
    for idx, paper in enumerate(papers, start=1):
        try:
            print(f"[{idx}/{len(papers)}] 要約中: {paper['original_title'][:60]}...")
            article = summarize_paper_to_article(paper)
            new_articles.append(article)
            time.sleep(4)  # APIレート制限を避けるための待機
        except Exception as e:
            print(f"エラー（スキップ）: {e}")

    if new_articles:
        # 新着記事を先頭に追加し、最大件数で保持
        updated_articles = (new_articles + articles)[:MAX_TOTAL_ARTICLES]
        with open(ARTICLES_FILE, "w", encoding="utf-8") as f:
            json.dump(updated_articles, f, ensure_ascii=False, indent=2)
        print(f"完了: {len(new_articles)}件の記事を {ARTICLES_FILE} に保存しました。")
    else:
        print("追加された記事はありませんでした。")


if __name__ == "__main__":
    main()
