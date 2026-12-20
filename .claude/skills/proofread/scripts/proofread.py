#!/usr/bin/env python3
"""MayMay サイトの表記ルールで、文章の「表記のゆれ」を見つけて直す。

使い方（リポジトリのどこからでも可）:
  python3 .claude/skills/proofread/scripts/proofread.py check <ファイルかフォルダ>...
  python3 .claude/skills/proofread/scripts/proofread.py fix   <ファイルかフォルダ>... [--dry-run]

  check : 直すべき箇所を一覧にするだけ（ファイルは変えない）
  fix   : 自動で直せるものを直して書き込む（--dry-run なら書き込まず一覧だけ）

対象: ブログの下書き（.md）、記事・ページ（.html）、blog/posts.json の title・excerpt。
HTML は本文・見出しと、description・alt などの文章だけを直す（リンク先・クラス名・script・style は触らない）。
フォルダを渡すと中の .html .md posts.json を調べる。ただし公開済みの過去記事（blog/<日付>/）と posts.json は、
書き換えたくないので既定では対象外（--include-posts で含める）。ファイルを直接渡せば、その記事も調べる。

ルールの一覧と理由は references/rules.md。ルールを足す・変えるときはこのファイルの RULES と合わせて直す。
標準ライブラリだけで動く。
"""
import argparse, os, re, sys

JP = 'ぁ-ゖァ-ヺー一-鿿々〆'          # 日本語の文字（中黒「・」は含めない）
D = '[0-9０-９]'
DASH = '[-－ー‐−‑–]'
H = lambda s: s.translate(str.maketrans('０１２３４５６７８９－ー‐−‑–', '0123456789------'))

# 施設名・建物名の正しい書き方（references/rules.md の「施設」と同じ内容）
BUILDINGS = {
    '光第八ビル': ['光第八ビル', '光第8ビル', '光第８ビル'],
    '姫島ローズハイツⅠ': ['姫島ローズハイツⅠ', '姫島ローズハイツI', '姫島ローズハイツ1', '姫島ローズハイツ１'],
}
ALIAS = {a: c for c, al in BUILDINGS.items() for a in al}
# 都道府県が抜けているときに補うための、市→都道府県の対応（この地域でよく出る市）
CITY_PREF = {c: '大阪府' for c in (
    '大阪市 堺市 岸和田市 豊中市 池田市 吹田市 泉大津市 高槻市 貝塚市 守口市 枚方市 茨木市 八尾市 泉佐野市 富田林市 '
    '寝屋川市 河内長野市 松原市 大東市 和泉市 箕面市 柏原市 羽曳野市 門真市 摂津市 高石市 藤井寺市 東大阪市 泉南市 '
    '四條畷市 交野市 大阪狭山市 阪南市').split()}
CITY_PREF.update({c: '兵庫県' for c in '神戸市 尼崎市 西宮市 芦屋市 伊丹市 宝塚市 川西市 明石市 姫路市'.split()})
CITY_PREF.update({'京都市': '京都府', '奈良市': '奈良県', '大津市': '滋賀県'})
KNOWN_CITIES = '|'.join(sorted(CITY_PREF, key=len, reverse=True))

# ---------------------------------------------------------------- 住所
ZIP = rf'〒[ 　]*(?P<z1>{D}{{3}})[ 　]*{DASH}?[ 　]*(?P<z2>{D}{{4}})'
ADDR = re.compile(
    rf'(?:{ZIP}[ 　]*)?'
    rf'(?:(?P<pref>北海道|東京都|京都府|大阪府|[一-鿿]{{2,3}}県)(?P<city>[一-鿿ぁ-ゖ]{{1,6}}[市郡])|(?P<city2>{KNOWN_CITIES}))'
    rf'(?P<ward>[一-鿿]{{1,4}}区)?(?P<town>[一-鿿ぁ-ゖァ-ヺ]{{1,8}}?)'
    rf'(?P<chome>{D}+)丁目(?P<ban>{D}+)番(?P<go>{D}+(?:{DASH}{D}+)?)号'
    rf'(?:'
    rf'(?P<sp>[ 　]*)(?P<bld>{"|".join(map(re.escape, sorted(ALIAS, key=len, reverse=True)))}|'
    rf'[{JP}A-Za-z0-9０-９]{{1,12}}?(?:ビル|ハイツ|マンション|ハウス|コーポ|荘|センター|プラザ|タワー|レジデンス|ヴィラ)[0-9０-９ⅠⅡⅢ]*)'
    rf'(?:[ 　]*(?P<fl>{D}+)階)?'
    rf'|(?P<glue>(?=[{JP}A-Za-z])(?![室線])(?!TEL|FAX|Tel|Fax|Google))'
    rf')?')


def fix_address(m):
    g = m.groupdict()
    out = ''
    if g['z1']:
        out += f"〒{H(g['z1'])}-{H(g['z2'])} "
    pref = g['pref'] or CITY_PREF.get(g['city2'], '')
    out += pref + (g['city'] or g['city2']) + (g['ward'] or '') + g['town']
    out += f"{H(g['chome'])}丁目{H(g['ban'])}番{H(g['go'])}号"
    if g['bld']:
        out += ' ' + ALIAS.get(g['bld'], g['bld']) + (f"{H(g['fl'])}階" if g['fl'] else '')
    elif g['glue'] is not None:
        out += ' '
    return out


# ---------------------------------------------------------------- 自動で直すルール
# (ルールID, 表示名, 正規表現, 置換)  上から順に適用する
def _paren(m):
    """日本語まじりのかっこだけを全角にする（(^_^) のような顔文字や、Markdown のリンク ](…) は触らない）。"""
    inner, s = m.group(1), m.string
    before = s[m.start() - 1] if m.start() else ''
    after = s[m.end()] if m.end() < len(s) else ''
    has_jp = lambda t: bool(re.search(f'[{JP}]', t))
    if has_jp(inner):
        ok = True
    else:                      # 中身が英数字・記号だけのとき：数字だけ（(06) など）なら全角。(^o^) (TT) のような顔文字は触らない
        ok = inner.isdigit() and (has_jp(before) or has_jp(after))
    if ok and inner.strip():
        return '（' + inner + '）'
    return m.group(0)


LEGAL = r'者総合|者手帳|者差別|者基本|者雇用|福祉|児通所|児相談|児入所|支援区分|年金|基礎年金'
OBSTACLE = r'物|競走|走|レース|を乗り越|を乗り切|を超|を越|を取り除|を除去'

RULES = [
    ('wave', '波線は「〜」', re.compile('～'), '〜'),
    ('digit', '数字は半角', re.compile('[０-９]+'), lambda m: H(m.group(0))),
    ('hyphen', '数字の間のハイフンは半角', re.compile(rf'(?<=[0-9])[－ー‐−‑–](?=[0-9])'), '-'),
    ('punct', '句読点は「、」「。」', re.compile('，'), '、'),
    ('punct', '句読点は「、」「。」', re.compile('．'), '。'),
    ('punct', '句読点は「、」「。」', re.compile(rf'(?<=[{JP}])\.(?:[ ]+|(?=\n|$|[」』）)]))'), '。'),
    ('punct', '句読点は「、」「。」', re.compile(rf'(?<=[{JP}]),(?:[ ]+|(?=\n|$|[{JP}「『（(]))'), '、'),
    ('paren', 'かっこは全角', re.compile(r'(?<!\])\(([^()\n]*)\)'), _paren),
    ('bld', '建物名の表記', re.compile('|'.join(sorted(map(re.escape, ALIAS), key=len, reverse=True))), lambda m: ALIAS[m.group(0)]),
    ('kodomo', '「こども」の表記', re.compile(r'(?:子供|子ども|こども)(?:達|たち)'), 'こどもたち'),
    ('kodomo', '「こども」の表記', re.compile(r'(?:子供|子ども)(?!・子育て|・若者)'), 'こども'),
    ('shogai', '「障がい」の表記', re.compile(rf'障碍'), '障がい'),
    ('shogai', '「障がい」の表記', re.compile(rf'障害(?!{LEGAL}|{OBSTACLE})'), '障がい'),
    ('maymay', '事業所名は「MayMay」', re.compile(r'May[ 　]+May'), 'MayMay'),
    ('hira', '補助動詞などはひらがな', re.compile(r'下さ(?=[いりるっら])'), 'くださ'),
    ('hira', '補助動詞などはひらがな', re.compile(r'(?<![山頂])頂(?=[きけくいかこ])'), 'いただ'),
    ('hira', '補助動詞などはひらがな', re.compile(r'戴(?=[きけくいかこ])'), 'いただ'),
    ('hira', '補助動詞などはひらがな', re.compile(r'(?<![一合極筆])致(?=し(?:ま|て|た))'), 'いた'),
    ('hira', '補助動詞などはひらがな', re.compile(r'出来(?=(?:る|ま[すし]|な[いくか]|た|て|ず|れば|そう))'), 'でき'),
    ('hira', '補助動詞などはひらがな', re.compile(r'問(?:い)?合(?:わ)?せ'), '問い合わせ'),
    ('hira', '補助動詞などはひらがな', re.compile(r'宜しく'), 'よろしく'),
    ('hira', '柔らかい言葉はひらがな', re.compile(r'是非(?![をのはが])'), 'ぜひ'),
    ('hira', '柔らかい言葉はひらがな', re.compile(r'皆様'), 'みなさま'),
    ('hira', '柔らかい言葉はひらがな', re.compile(r'皆(?=さ[まん])'), 'みな'),
    ('hira', '柔らかい言葉はひらがな', re.compile(r'出来事'), 'できごと'),
    ('hira', '柔らかい言葉はひらがな', re.compile(r'出来上が'), 'できあが'),
    ('hira', '柔らかい言葉はひらがな', re.compile(r'沢山'), 'たくさん'),
    ('hira', '柔らかい言葉はひらがな', re.compile(r'有難う'), 'ありがとう'),
    ('hira', '柔らかい言葉はひらがな', re.compile(r'様々'), 'さまざま'),
    ('hira', '柔らかい言葉はひらがな', re.compile(r'可愛'), 'かわい'),
    ('hira', '柔らかい言葉はひらがな', re.compile(r'美味(?=し)'), 'おい'),
    ('hira', '柔らかい言葉はひらがな', re.compile(r'色んな'), 'いろんな'),
    ('hira', '柔らかい言葉はひらがな', re.compile(r'お子様'), 'お子さま'),
    ('fwspace', '全角スペースは半角スペース', re.compile('　'), ' '),
    ('space', '英字と日本語の間に空白を置かない', re.compile(rf'(?<=[A-Za-z])[ ]+(?=[{JP}])|(?<=[{JP}])[ ]+(?=[A-Za-z])'), ''),
]
# 住所は専用の処理（RULES より先に適用する）
LABELS = {'addr': '住所の様式', **{r[0]: r[1] for r in RULES}}


def _ctx(s, a, b, mid):
    return '…' + s[max(0, a - 8):a].replace('\n', '⏎') + '【' + mid.replace('\n', '⏎') + '】' + s[b:b + 8].replace('\n', '⏎') + '…'


def fix_text(s, line0, rec):
    """1つの文章の断片を直す。直した箇所を rec(ルールID, 前, 後, 行) に渡す。"""
    def run(rid, pat, repl, s):
        def cb(m):
            out = repl(m) if callable(repl) else m.expand(repl)
            if out != m.group(0):
                rec(rid, _ctx(m.string, m.start(), m.end(), m.group(0)), out, line0 + m.string.count('\n', 0, m.start()))
            return out
        return pat.sub(cb, s)
    s = run('addr', ADDR, fix_address, s)
    for rid, _, pat, repl in RULES:
        s = run(rid, pat, repl, s)
    return s


# ---------------------------------------------------------------- 直せないが知らせるもの
FLAGS = [
    ('addr_style', '住所は「X丁目X番X号」の形で書きます',
     re.compile(r'(?:区|町|市)[^\s0-9０-９]{0,8}[0-9０-９]+[-－][0-9０-９]+[-－][0-9０-９]+')),
    ('addr_pref', '住所の都道府県がわかりません（市名から補えませんでした）',
     re.compile(rf'(?P<pref>北海道|東京都|京都府|大阪府|[一-鿿]{{2,3}}県)?(?:(?![府県都道])[一-鿿ぁ-ゖ]){{1,5}}市[一-鿿]{{0,4}}区?[一-鿿ぁ-ゖァ-ヺ]{{1,8}}{D}+丁目')),
    ('half_punct', '日本語の語のあいだの「.」は「・」か「、」のどれが正しいか判断が必要です',
     re.compile(rf'(?<=[{JP}])\.(?=[{JP}])')),
]


def flag_text(s, line0, flag):
    for rid, msg, pat in FLAGS:
        for m in pat.finditer(s):
            if rid == 'addr_pref' and m.group('pref'):
                continue
            flag(rid, msg, _ctx(s, m.start(), m.end(), m.group(0)), line0 + s.count('\n', 0, m.start()))


URL = re.compile(r'https?://\S+|[\w.+-]+@[\w-]+\.[\w.-]+')


def process(s, line0, rec, flag):
    """URL・メールアドレスは除いて、直す／知らせる。直した文章を返す。"""
    out, pos = [], 0
    for m in URL.finditer(s):
        out.append(fix_text(s[pos:m.start()], line0 + s.count('\n', 0, pos), rec)); out.append(m.group(0)); pos = m.end()
    out.append(fix_text(s[pos:], line0 + s.count('\n', 0, pos), rec))
    fixed = ''.join(out)
    flag_text(fixed, line0, flag)
    return fixed


# ---------------------------------------------------------------- ファイルの種類ごとの読み方
HTML_TOKEN = re.compile(r'(<!--.*?-->|<script\b.*?</script>|<style\b.*?</style>|<[^>]+>)', re.S | re.I)
ATTR = re.compile(r'''(\b(?:content|alt|title|aria-label|placeholder)\s*=\s*)(")([^"]*)(")|(\b(?:content|alt|title|aria-label|placeholder)\s*=\s*)(')([^']*)(')''', re.I)


def proc_html(src, rec, flag):
    out, line = [], 1
    for tok in HTML_TOKEN.split(src):
        if tok == '':
            continue
        if tok.startswith('<') and HTML_TOKEN.fullmatch(tok):
            if tok.startswith(('<!--', '<script', '<style', '<SCRIPT', '<STYLE')):
                out.append(tok)
            else:
                def attr(m):
                    g = [x for x in m.groups() if x is not None]
                    return g[0] + g[1] + process(g[2], line + src_count(tok, m.start()), rec, flag) + g[3]
                out.append(ATTR.sub(attr, tok))
        else:
            out.append(process(tok, line, rec, flag))
        line += tok.count('\n')
    return ''.join(out)


def src_count(tok, pos):
    return tok.count('\n', 0, pos)


MD_IMG = re.compile(r'(!\[)([^\]]*)(\]\([^)]*\))')


def proc_md(src, rec, flag):
    lines = src.split('\n')
    out, fm = [], False
    for i, ln in enumerate(lines, 1):
        raw = ln.rstrip('\r'); cr = ln[len(raw):]
        if i == 1 and raw.strip() == '---':
            fm = True; out.append(ln); continue
        if fm:
            if raw.strip() == '---':
                fm = False; out.append(ln); continue
            m = re.match(r'(title:\s*)(.*)$', raw)
            out.append((m.group(1) + process(m.group(2), i, rec, flag) + cr) if m else ln)
            continue
        if re.fullmatch(r'\s*https?://\S+\s*', raw):
            out.append(ln); continue
        parts, pos = [], 0
        for m in MD_IMG.finditer(raw):
            parts.append(process(raw[pos:m.start()], i, rec, flag)); parts.append(m.group(1) + process(m.group(2), i, rec, flag) + m.group(3)); pos = m.end()
        parts.append(process(raw[pos:], i, rec, flag))
        out.append(''.join(parts) + cr)
    return '\n'.join(out)


JSON_VAL = re.compile(r'("(?:title|excerpt)"\s*:\s*")((?:[^"\\]|\\.)*)(")')


def proc_json(src, rec, flag):
    lines = src.split('\n')
    return '\n'.join(JSON_VAL.sub(lambda m: m.group(1) + process(m.group(2), i, rec, flag) + m.group(3), ln) for i, ln in enumerate(lines, 1))


def proc_text(src, rec, flag):
    return process(src, 1, rec, flag)


PAST_POST = re.compile(r'(?:^|[/\\])blog[/\\](?:\d{8}-\d{2}[/\\]index\.html|posts\.json)$')


def collect(paths, include_posts=False):
    """対象のファイル一覧。フォルダを渡したとき、公開済みの過去記事（blog/<日付>/）と posts.json は、
    書き換えたくないので既定では除く（--include-posts で含める）。ファイルを直接渡したときは、そのまま対象にする。"""
    files, skipped = [], 0
    for p in paths:
        if os.path.isdir(p):
            for root, dirs, fs in os.walk(p):
                dirs[:] = [d for d in dirs if d not in ('.git', 'node_modules', 'images', 'uploads')]
                for f in sorted(fs):
                    if f.endswith(('.html', '.md')) or f == 'posts.json':
                        q = os.path.join(root, f)
                        if not include_posts and PAST_POST.search(q.replace(os.sep, '/')):
                            skipped += 1
                        else:
                            files.append(q)
        elif os.path.isfile(p):
            files.append(p)
        else:
            sys.exit(f'エラー: {p} が見つかりません')
    return sorted(files), skipped


def main():
    ap = argparse.ArgumentParser(description='MayMay の表記ルールで文章を校正する')
    ap.add_argument('cmd', choices=['check', 'fix'])
    ap.add_argument('paths', nargs='+')
    ap.add_argument('--dry-run', action='store_true')
    ap.add_argument('--include-posts', action='store_true', help='フォルダ指定のとき、公開済みの過去記事と posts.json も対象にする')
    a = ap.parse_args()
    files, skipped = collect(a.paths, a.include_posts)
    if skipped:
        print(f'（公開済みの過去記事 {skipped} 件は対象外です。含めるときは --include-posts）')
    if not files:
        sys.exit('エラー: 対象のファイル（.html .md posts.json）がありません')
    total, counts, flags_n = 0, {}, 0
    for f in files:
        src = open(f, encoding='utf-8', newline='').read()
        fixes, flags = [], []
        rec = lambda rid, before, after, line: fixes.append((line, rid, before, after))
        flag = lambda rid, msg, ctx, line: flags.append((line, rid, msg, ctx))
        proc = proc_html if f.endswith('.html') else proc_json if f.endswith('.json') else proc_md if f.endswith('.md') else proc_text
        new = proc(src, rec, flag)
        if not fixes and not flags:
            continue
        print(f'\n■ {f}')
        for line, rid, before, after in sorted(fixes):
            print(f'  {line}行目 [{LABELS[rid]}] {before} → 「{after}」')
            counts[rid] = counts.get(rid, 0) + 1
        for line, rid, msg, ctx in sorted(flags):
            print(f'  {line}行目 [要確認] {msg} {ctx}')
            flags_n += 1
        total += len(fixes)
        if a.cmd == 'fix' and not a.dry_run and new != src:
            open(f, 'w', encoding='utf-8', newline='').write(new)
    verb = '直しました' if a.cmd == 'fix' and not a.dry_run else '直せます'
    if not total and not flags_n:
        print('表記のゆれは見つかりませんでした')
        return
    print(f'\n自動で{verb}: {total}件（' + '、'.join(f'{LABELS[k]} {v}' for k, v in counts.items()) + f'）／ 要確認: {flags_n}件')
    if a.cmd == 'check' and total:
        print('直すときは check を fix に変えて実行します')


if __name__ == '__main__':
    main()
