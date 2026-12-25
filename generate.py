"""GlobalLens 文章語音產生器

從 Apps Script 讀取所有文章（本週 + 歷史），把還沒有音檔的文章用 edge-tts 產生 MP3，
存到 audio/，並更新 audio/index.json（英文標題 → 檔名）。
文章裡的每個單字也各做一個音檔（audio/words/w_xxx.mp3），清單在 audio/words.json。
GitHub Actions 每週日自動執行；本機也可直接 `python generate.py`。
"""
import asyncio
import hashlib
import json
import os
import re
import sys
import urllib.request

import edge_tts

API_URL = "https://script.google.com/macros/s/AKfycbw8nR2nIxaSsW5wrSpV0pQIUT934jWkb2197LBl-2XTxc-3OiJV1k8YHCqqn8L65a05Hg/exec"
VOICE = "en-US-EmmaMultilingualNeural"
RATE = "-5%"
AUDIO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "audio")
INDEX_PATH = os.path.join(AUDIO_DIR, "index.json")
WORDS_DIR = os.path.join(AUDIO_DIR, "words")
WORDS_PATH = os.path.join(AUDIO_DIR, "words.json")
WORD_CONCURRENCY = 8


def fetch_articles():
    raw = urllib.request.urlopen(API_URL, timeout=60).read().decode("utf-8")
    data = json.loads(raw)
    articles = list(data.get("latestArticles") or [])
    for week in data.get("archive") or []:
        articles.extend(week.get("articles") or [])
    return [a for a in articles if a.get("title") and a.get("text")]


def file_name(title):
    return hashlib.sha1(title.strip().encode("utf-8")).hexdigest()[:16] + ".mp3"


def word_slug(word):
    """檔名代號。規則必須和前端 index.html 的 wordSlug() 完全相同。"""
    return re.sub(r"[^a-z0-9]+", "_", word.lower()).strip("_")


def collect_words(articles):
    words = {}
    for art in articles:
        for token in art["text"].split():
            slug = word_slug(token)
            if slug:
                # 去掉前後標點，保留 don't、well-known 這類字中間的符號
                words.setdefault(slug, re.sub(r"^[^\w$]+|[^\w%]+$", "", token.replace("\u2019", "'")))
    return words


async def make_words(articles):
    os.makedirs(WORDS_DIR, exist_ok=True)
    words = collect_words(articles)
    sem = asyncio.Semaphore(WORD_CONCURRENCY)
    failed = []

    async def one(slug, spoken):
        path = os.path.join(WORDS_DIR, f"w_{slug}.mp3")
        if os.path.exists(path):
            return
        async with sem:
            for attempt in range(4):
                try:
                    await edge_tts.Communicate(spoken, VOICE, rate=RATE).save(path + ".part")
                    os.replace(path + ".part", path)
                    return
                except Exception as e:
                    err = e
                    await asyncio.sleep(2 * (attempt + 1))
            failed.append(slug)
            print("❌ 單字", spoken, err)

    await asyncio.gather(*(one(s, w) for s, w in words.items()))
    done = sorted(f[2:-4] for f in os.listdir(WORDS_DIR) if f.endswith(".mp3"))
    with open(WORDS_PATH, "w", encoding="utf-8") as f:
        json.dump(done, f, separators=(",", ":"))
    print(f"單字 {len(words)} 個，音檔 {len(done)} 個，失敗 {len(failed)}")
    return len(failed)


async def synthesize(article, path):
    # 先念標題，停頓後念內文；段落換行讓語音自然停頓
    text = article["title"].strip() + ".\n\n" + article["text"].strip()
    tmp = path + ".part"
    await edge_tts.Communicate(text, VOICE, rate=RATE).save(tmp)
    os.replace(tmp, path)


async def main():
    sys.stdout.reconfigure(encoding="utf-8")
    os.makedirs(AUDIO_DIR, exist_ok=True)
    index = {}
    if os.path.exists(INDEX_PATH):
        with open(INDEX_PATH, encoding="utf-8") as f:
            index = json.load(f)

    articles = fetch_articles()
    created, failed = 0, 0
    for art in articles:
        title = art["title"].strip()
        name = file_name(title)
        path = os.path.join(AUDIO_DIR, name)
        if not os.path.exists(path):
            try:
                await synthesize(art, path)
                created += 1
                print("✅", title)
            except Exception as e:  # 單篇失敗不影響其他篇，下次執行會再補
                failed += 1
                print("❌", title, e)
                continue
        index[title] = name

    with open(INDEX_PATH, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, indent=1, sort_keys=True)
    print(f"共 {len(articles)} 篇，新增 {created} 個音檔，失敗 {failed}")
    failed += await make_words(articles)
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())
