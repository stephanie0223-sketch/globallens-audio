# GlobalLens 文章語音

GlobalLens 雙語新聞的文章朗讀 MP3（edge-tts，Emma 語音）。

- `generate.py`：從 Google Sheet（Apps Script）讀取文章，補做缺少的全文與單字音檔，更新 `audio/index.json`、`audio/words.json`
- `.github/workflows/audio.yml`：每週六台灣時間 20:17、22:17 與週日 08:17 自動執行，也可在 Actions 頁手動執行（Run workflow）
- 網頁直接讀取：`https://raw.githubusercontent.com/stephanie0223-sketch/globallens-audio/main/audio/`（不需要開 GitHub Pages）
