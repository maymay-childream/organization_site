#!/usr/bin/env python3
"""MayMay ブログの記事を追加・削除し、前後の記事のリンクをつなぎ直す。

使い方（リポジトリのどこからでも可）:
  python3 .claude/skills/blog-post/scripts/new_post.py add 下書き.md [--dry-run]
  python3 .claude/skills/blog-post/scripts/new_post.py remove 20261215-01 [--dry-run]
  python3 .claude/skills/blog-post/scripts/new_post.py relink [--dry-run]
  python3 .claude/skills/blog-post/scripts/new_post.py preview 写真1.HEIC 写真2.jpg ...
    （写真の説明文を作るために、向きを直した縮小版の JPEG を /tmp に作って、その場所を表示する。ファイルは変更しない）

下書き（Markdown 風のテキスト）:
  ---
  title: 秋の遠足
  date: 2026-12-15        # 省略すると今日（日本時間）
  thumb: 2                # 一覧のサムネイルに使う写真の番号。省略すると1枚目
  ---
  本文。1行の改行はそのまま改行、空行で段落が分かれる。
  URL（https://…）は自動でリンクになる。

  ![写真の説明（省略可）](/Users/…/IMG_0001.HEIC)
  ![](写真2.jpg)          # 写真が続くと2列に並ぶ。1枚だけなら横幅いっぱい
  https://youtu.be/xxxxxxxxxxx   # YouTube の URL だけの行は動画として埋め込む

必要なもの: Python 3 と Pillow・pillow-heif（pip install -r .claude/skills/blog-post/requirements.txt）。
Windows・Mac・Linux（Claude Code on the web の作業環境）のどれでも動く。
"""
import argparse, html, json, os, re, shutil, subprocess, sys, tempfile
from datetime import datetime, timedelta, timezone

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
BLOG = os.path.join(REPO, 'public', 'blog')
IMAGES = os.path.join(REPO, 'public', 'images', 'blog')
INDEX = os.path.join(BLOG, 'posts.json')
SITE = '児童発達支援・放課後等デイサービスMayMay'
JST = timezone(timedelta(hours=9))
MAX_W, THUMB_W, QUALITY = 1200, 600, 78
SLUG_RE = re.compile(r'^\d{8}-\d{2}$')
YT_RE = re.compile(r'^https?://(?:www\.)?(?:youtu\.be/|youtube\.com/(?:watch\?v=|shorts/|embed/))([\w-]{11})\S*$')
e = lambda s: html.escape(s, quote=True)

WAVE = '<div class="cd-wave cd-wave--flip" style="color:var(--pink-50)" aria-hidden="true"><svg viewBox="0 0 1440 60" preserveAspectRatio="none"><path fill="currentColor" d="M0 34C180 8 360 8 540 26s360 34 540 18 270-34 360-30v46H0z"/></svg></div>'
DOTS = '<span class="cd-pagehead__dot cd-pagehead__dot--a cd-float" aria-hidden="true"></span><span class="cd-pagehead__dot cd-pagehead__dot--b cd-float" aria-hidden="true"></span>'


def die(msg):
    sys.exit(f'エラー: {msg}')


# ---------- posts.json ----------
def load_index():
    return json.load(open(INDEX, encoding='utf-8'))


def save_index(items, dry):
    if dry: return
    with open(INDEX, 'w', encoding='utf-8') as f:
        f.write('[\n' + ',\n'.join(json.dumps(x, ensure_ascii=False) for x in items) + '\n]\n')


def slug_of(item):
    return item['url'].strip('/').split('/')[-1]


def sort_key(item):
    return (item['date'], slug_of(item))  # 新しい順に並べるときは reverse=True


# ---------- 下書きの読み込み ----------
def parse_draft(path):
    text = open(path, encoding='utf-8').read().replace('\r\n', '\n')
    meta = {}
    m = re.match(r'---\n(.*?)\n---\n?', text, re.S)
    if m:
        for line in m.group(1).splitlines():
            if ':' in line:
                k, v = line.split(':', 1)
                meta[k.strip()] = v.split('#', 1)[0].strip()
        text = text[m.end():]
    title = meta.get('title', '').strip()
    if not title: die('下書きに title がありません')
    date = meta.get('date') or datetime.now(JST).strftime('%Y-%m-%d')
    try: datetime.strptime(date, '%Y-%m-%d')
    except ValueError: die(f'date は 2026-12-15 の形で書いてください（今: {date}）')
    base = os.path.dirname(os.path.abspath(path))
    blocks = []  # ('text', [lines]) / ('image', path, alt) / ('video', id)
    for line in text.split('\n'):
        s = line.strip()
        im = re.fullmatch(r'!\[(.*?)\]\((.+?)\)', s)
        yt = YT_RE.match(s)
        if im:
            p = os.path.expanduser(im.group(2).strip().strip('<>'))
            p = p if os.path.isabs(p) else os.path.join(base, p)
            if not os.path.exists(p): die(f'写真が見つかりません: {p}')
            blocks.append(('image', p, im.group(1).strip()))
        elif yt:
            blocks.append(('video', yt.group(1)))
        elif s:
            if blocks and blocks[-1][0] == 'text' and blocks[-1][1][-1] is not None:
                blocks[-1][1][-1].append(s)
            elif blocks and blocks[-1][0] == 'text':
                blocks[-1][1][-1] = [s]
            else:
                blocks.append(('text', [[s]]))
        else:
            if blocks and blocks[-1][0] == 'text' and blocks[-1][1][-1] is not None:
                blocks[-1][1].append(None)  # 段落の区切り
    for b in blocks:
        if b[0] == 'text':
            b[1][:] = [p for p in b[1] if p]
    if not any(b[0] == 'text' for b in blocks) and not any(b[0] == 'image' for b in blocks):
        die('本文も写真もありません')
    thumb = int(meta['thumb']) if meta.get('thumb', '').isdigit() else 1
    return dict(title=title, date=date, blocks=blocks, thumb=thumb)


def linkify(line):
    out, last = [], 0
    for m in re.finditer(r'https?://[^\s<>「」（）]+', line):
        out.append(e(line[last:m.start()]))
        u = m.group(0)
        out.append(f'<a href="{e(u)}" target="_blank" rel="noopener">{e(u)}</a>')
        last = m.end()
    out.append(e(line[last:]))
    return ''.join(out)


# ---------- 写真 ----------
INSTALL = 'pip install -r .claude/skills/blog-post/requirements.txt'


def pil():
    try:
        from PIL import Image, ImageOps
    except ImportError:
        die(f'画像を扱う部品（Pillow）が入っていません。先に実行してください: {INSTALL}')
    return Image, ImageOps


def open_image(src):
    Image, ImageOps = pil()
    path = src
    if src.lower().endswith(('.heic', '.heif')):
        # iPhone の HEIC 写真：pillow-heif で読む。入っていない Mac だけは標準の sips で JPEG にしてから読む
        try:
            from pillow_heif import register_heif_opener
            register_heif_opener()
        except ImportError:
            if not shutil.which('sips'):
                die(f'HEIC 写真を読む部品（pillow-heif）が入っていません。先に実行してください: {INSTALL}')
            fd, path = tempfile.mkstemp(suffix='.jpg'); os.close(fd)
            subprocess.run(['sips', '-s', 'format', 'jpeg', src, '--out', path], check=True, capture_output=True)
    try:
        im = ImageOps.exif_transpose(Image.open(path))  # スマホ写真の向きを直す
    except Exception as ex:
        die(f'写真を開けません（壊れているか、対応していない形式です）: {src}（{ex}）')
    return im.convert('RGB') if im.mode not in ('RGB', 'RGBA') else im


def save_webp(im, dst, max_w):
    if im.width > max_w:
        im = im.resize((max_w, round(im.height * max_w / im.width)))
    im.save(dst, 'WEBP', quality=QUALITY, method=6)
    return im.size


# ---------- HTML ----------
def head(title, desc, og):
    return f'''<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{e(title)}｜{SITE}</title>
<meta name="description" content="{e(desc)}">
<meta property="og:type" content="article">
<meta property="og:title" content="{e(title)}｜{SITE}">
<meta property="og:description" content="{e(desc)}">
<meta property="og:image" content="{og}">
<meta name="theme-color" content="#fffaf2">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Zen+Maru+Gothic:wght@500;700&family=Quicksand:wght@600;700&display=swap">
<link rel="stylesheet" href="/assets/css/style.css">
</head>
<body id="top">
<div data-include="header" data-current="/blog/"></div>
<main id="main">
'''


def fmt(d):
    return d.replace('-', '.')


def nav_html(older, newer):
    pn = (f'<a href="{older["url"]}"><small>← 前の記事</small><time datetime="{older["date"]}">{fmt(older["date"])}</time>{e(older["title"])}</a>'
          if older else '<span></span>')
    if newer:
        pn += f'<a class="pg-prevnext__next" href="{newer["url"]}"><small>次の記事 →</small><time datetime="{newer["date"]}">{fmt(newer["date"])}</time>{e(newer["title"])}</a>'
    return f'<nav class="pg-prevnext" aria-label="前後の記事">{pn}</nav>'


def page_html(item, body, og, older, newer):
    t = item['title']
    return head(t, item['excerpt'], og) + f'''<section class="cd-pagehead">
  {DOTS}
  <div class="cd-wrap"><nav class="cd-crumbs" aria-label="パンくずリスト"><a href="/">トップ</a> <span aria-hidden="true">›</span> <a href="/blog/">お知らせ・ブログ</a> <span aria-hidden="true">›</span> <span aria-current="page">{e(t)}</span></nav>
  <span class="cd-eyebrow cd-blur">News &amp; Blog</span><p class="cd-pagehead__title cd-blur" style="animation-delay:.1s">お知らせ・ブログ</p></div>
</section>{WAVE}<section class="cd-section"><div class="cd-wrap">
 <article class="cd-article cd-reveal">
  <div class="cd-post__meta"><time datetime="{item["date"]}">{fmt(item["date"])}</time></div>
  <h1>{e(t)}</h1>
  {body}
  {nav_html(older, newer)}
 </article>
 <div class="tp-more"><a class="cd-btn cd-btn--secondary" href="/blog/">一覧へ戻る<span class="cd-btn__arrow" aria-hidden="true">→</span></a></div></div></section>
</main>
<div data-include="footer"></div>
<script src="/assets/js/main.js" defer></script>
</body>
</html>
'''


# ---------- 前後の記事リンク ----------
def relink(items, slugs, dry, log):
    """items（新しい順）のうち slugs の記事の「前の記事／次の記事」を posts.json に合わせて書き直す"""
    pos = {slug_of(x): i for i, x in enumerate(items)}
    for s in slugs:
        if s not in pos: continue
        i = pos[s]
        newer = items[i - 1] if i > 0 else None
        older = items[i + 1] if i + 1 < len(items) else None
        f = os.path.join(BLOG, s, 'index.html')
        if not os.path.exists(f):
            log.append(f'  ! 記事ページがありません: /blog/{s}/'); continue
        src = open(f, encoding='utf-8').read()
        new, n = re.subn(r'<nav class="pg-prevnext".*?</nav>', lambda m: nav_html(older, newer), src, count=1, flags=re.S)
        if n == 0:
            log.append(f'  ! 前後の記事の欄が見つかりません: /blog/{s}/'); continue
        if new != src:
            log.append(f'  前後の記事を更新: /blog/{s}/')
            if not dry: open(f, 'w', encoding='utf-8').write(new)


def neighbors(items, slug):
    i = [slug_of(x) for x in items].index(slug)
    return [slug_of(items[j]) for j in (i - 1, i + 1) if 0 <= j < len(items)]


# ---------- コマンド ----------
def cmd_add(a):
    d = parse_draft(a.draft)
    items = load_index()
    day = d['date'].replace('-', '')
    used = {slug_of(x) for x in items} | set(os.listdir(BLOG))
    n = 1
    while f'{day}-{n:02d}' in used: n += 1
    slug = f'{day}-{n:02d}'
    imgdir = os.path.join(IMAGES, slug)
    log = [f'スラッグ: {slug}', f'記事ページ: /blog/{slug}/']
    # 写真はすべて先に開いて確かめる（途中で失敗してもファイルを書きかけにしないため）
    opened = {id(b): open_image(b[1]) for b in d['blocks'] if b[0] == 'image'}

    # 本文（写真は保存しながら組み立てる）
    parts, gallery, k, imgs = [], [], 0, []
    def flush():
        if gallery:
            cls = 'pg-gallery' + (' pg-gallery--single' if len(gallery) == 1 else '')
            parts.append(f'<div class="{cls}">' + ''.join(gallery) + '</div>'); gallery.clear()
    if not a.dry_run: os.makedirs(imgdir, exist_ok=True)
    for b in d['blocks']:
        if b[0] == 'image':
            k += 1
            url = f'/images/blog/{slug}/{k}.webp'
            im = opened[id(b)]
            w, h = save_webp(im, os.path.join(imgdir, f'{k}.webp'), MAX_W) if not a.dry_run else (min(im.width, MAX_W), round(im.height * min(im.width, MAX_W) / im.width))
            imgs.append((im, url))
            gallery.append(f'<figure><a href="{url}" data-lightbox><img src="{url}" alt="{e(b[2])}" width="{w}" height="{h}" loading="lazy"></a></figure>')
        elif b[0] == 'text':
            flush(); parts.append(''.join('<p>' + '<br>'.join(linkify(l) for l in p) + '</p>' for p in b[1]))
        else:
            flush(); parts.append(f'<div class="pg-video"><iframe src="https://www.youtube-nocookie.com/embed/{b[1]}" title="YouTube 動画" loading="lazy" allow="accelerometer; encrypted-media; gyroscope; picture-in-picture" allowfullscreen></iframe></div>')
    flush()
    log.append(f'写真: {k} 枚（WebP・横幅最大 {MAX_W}px）')

    # サムネイル（一覧・トップ用）
    if imgs:
        ti = min(max(d['thumb'], 1), len(imgs)) - 1
        thumb = f'/images/blog/{slug}/thumb.webp'
        if not a.dry_run: save_webp(imgs[ti][0], os.path.join(imgdir, 'thumb.webp'), THUMB_W)
        og = imgs[0][1]
    else:
        thumb, og = '/images/facility_entrance.webp', '/images/hero_shop.jpg'
        log.append('  （写真がないので、一覧のサムネイルは施設の写真になります）')

    plain = ' '.join(' '.join(' '.join(p) for p in b[1]) for b in d['blocks'] if b[0] == 'text')
    plain = re.sub(r'\s+', ' ', plain).strip()
    excerpt = plain[:70] + ('…' if len(plain) > 70 else '')
    item = dict(url=f'/blog/{slug}/', title=d['title'], date=d['date'], thumb=thumb, excerpt=excerpt)

    items = sorted(items + [item], key=sort_key, reverse=True)
    i = items.index(item)
    newer = items[i - 1] if i > 0 else None
    older = items[i + 1] if i + 1 < len(items) else None
    if not a.dry_run:
        os.makedirs(os.path.join(BLOG, slug), exist_ok=True)
        open(os.path.join(BLOG, slug, 'index.html'), 'w', encoding='utf-8').write(page_html(item, '\n  '.join(parts), og, older, newer))
    save_index(items, a.dry_run)
    log.append(f'posts.json: {i + 1} 番目に追加（全 {len(items)} 件）')
    relink(items, [slug_of(x) for x in (older, newer) if x], a.dry_run, log)
    print(('[確認のみ・ファイルは変更していません]\n' if a.dry_run else '') + '\n'.join(log))


def cmd_remove(a):
    if not SLUG_RE.match(a.slug): die('スラッグは 20261215-01 の形で指定してください')
    items = load_index()
    if a.slug not in [slug_of(x) for x in items]: die(f'posts.json に /blog/{a.slug}/ がありません')
    near = neighbors(items, a.slug)
    items = [x for x in items if slug_of(x) != a.slug]
    log = [f'削除: /blog/{a.slug}/ と /images/blog/{a.slug}/、posts.json の1件']
    if not a.dry_run:
        shutil.rmtree(os.path.join(BLOG, a.slug), ignore_errors=True)
        shutil.rmtree(os.path.join(IMAGES, a.slug), ignore_errors=True)
    save_index(items, a.dry_run)
    relink(items, near, a.dry_run, log)
    print(('[確認のみ・ファイルは変更していません]\n' if a.dry_run else '') + '\n'.join(log))


def cmd_relink(a):
    items = load_index()
    log = []
    relink(items, [slug_of(x) for x in items], a.dry_run, log)
    print(('[確認のみ]\n' if a.dry_run else '') + ('\n'.join(log) or '前後の記事のリンクはすべて posts.json と一致しています'))


def cmd_preview(a):
    """写真を見て説明文（ALT）を書くための、向き補正済みの縮小 JPEG を /tmp に作る。HEIC もここで見られる形になる。"""
    out = os.path.join(tempfile.gettempdir(), 'maymay-blog', 'preview')
    os.makedirs(out, exist_ok=True)
    for i, src in enumerate(a.photos, 1):
        if not os.path.isfile(src):
            print(f'{src}\t見つかりません'); continue
        im = open_image(src)
        if im.mode == 'RGBA':
            im = im.convert('RGB')
        if max(im.size) > 1024:
            r = 1024 / max(im.size); im = im.resize((round(im.width * r), round(im.height * r)))
        dst = os.path.join(out, f'{i:02d}-{re.sub(r"[^A-Za-z0-9._-]+", "_", os.path.splitext(os.path.basename(src))[0])}.jpg')
        im.save(dst, 'JPEG', quality=80)
        print(f'{src}\t{dst}')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='MayMay ブログの記事を追加・削除する')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('add', help='下書きから記事を追加'); p.add_argument('draft'); p.add_argument('--dry-run', action='store_true')
    p = sub.add_parser('remove', help='記事を削除'); p.add_argument('slug'); p.add_argument('--dry-run', action='store_true')
    p = sub.add_parser('relink', help='全記事の前後リンクを posts.json に合わせる'); p.add_argument('--dry-run', action='store_true')
    p = sub.add_parser('preview', help='写真の説明文を作るために、見やすい縮小版を /tmp に作る'); p.add_argument('photos', nargs='+')
    a = ap.parse_args()
    {'add': cmd_add, 'remove': cmd_remove, 'relink': cmd_relink, 'preview': cmd_preview}[a.cmd](a)
