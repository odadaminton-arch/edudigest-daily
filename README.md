# EduDigest Daily（教育論文デイリー）

最新の教育系学術論文を毎日5件自動収集し、Gemini APIで約1,000字の日本語Web記事に要約して公開するアプリケーションです。

## ファイル構成
- `index.html` : Webアプリ本体（Safariの「Dockに追加」でMacアプリ化に対応）
- `articles.json` : 記事データ（初期サンプル5件入り・毎日自動更新）
- `scripts/fetch_and_summarize.py` : 論文収集＆Gemini要約スクリプト
- `.github/workflows/daily_update.yml` : 毎日朝7時（日本時間）に自動実行する設定
- `requirements.txt` : Pythonライブラリ一覧
