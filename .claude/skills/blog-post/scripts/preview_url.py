#!/usr/bin/env python3
"""プルリクエストの Cloudflare コメントから、記事の確認用ページの URL を作って表示する。

Cloudflare（Workers Builds）はプルリクエストに1つだけコメントを付け、ビルドが進むたびに
同じコメントを書き換える。コメントに載るのはサイトのトップ（https://<id>-childream.<…>.workers.dev）
だけなので、記事のアドレスを後ろに足して、ワンクリックで記事に飛べる URL にする。

使い方:
  python3 .claude/skills/blog-post/scripts/preview_url.py <PR番号> <記事のアドレス> [--timeout 900] [--interval 20]
  python3 .claude/skills/blog-post/scripts/preview_url.py --stdin <記事のアドレス>   # コメント本文を標準入力から渡す

  記事のアドレス: 20261215-01 のような名前。削除のときは省略（一覧ページ /blog/ を案内する）。

終了コード: 0=URL を表示 / 2=時間切れ（まだビルド中） / 3=ビルド失敗 / 1=そのほかのエラー
必要なもの: gh（--stdin を使うなら不要）。
"""
import argparse, base64, json, re, subprocess, sys, time

MARK = '[cloudflare-bot-data]:'


def die(msg, code=1):
    print(f'エラー: {msg}', file=sys.stderr)
    sys.exit(code)


def gh(*args):
    try:
        r = subprocess.run(['gh', *args], capture_output=True, text=True)
    except FileNotFoundError:
        die('gh コマンドがありません。コメント本文を --stdin で渡してください')
    if r.returncode:
        die(r.stderr.strip() or 'gh の実行に失敗しました')
    return r.stdout


def parse(body):
    """コメント本文 → 行の一覧（commit_hash, status, deployment_urls など）。読めなければ None。"""
    m = re.search(r'\[cloudflare-bot-data\]:\s*#([A-Za-z0-9+/=_-]+)', body)
    if m:
        try:
            return json.loads(base64.b64decode(m.group(1) + '=' * (-len(m.group(1)) % 4))).get('rows', [])
        except Exception:
            pass
    # 予備：本文の表から直接 URL を拾う
    urls = re.findall(r'href="(https://[^"]+\.workers\.dev)"', body)
    if urls:
        failed = re.search(r'Fail|Error', body)
        return [{'commit_hash': '', 'status': 'Failed' if failed else 'Deployed', 'deployment_urls': urls[:1]}]
    return None


def fetch(pr):
    out = gh('api', f'repos/{{owner}}/{{repo}}/issues/{pr}/comments', '--paginate',
             '-q', f'[.[]|select(.body|startswith("{MARK}"))]|last|.body // empty')
    info = gh('pr', 'view', str(pr), '--json', 'headRefOid,headRefName', '-q', '.headRefOid + " " + .headRefName').split()
    head = info[0]
    # プッシュ直後は GitHub が古い先頭コミットを返すことがあるので、いま作業中のブランチなら手元の HEAD を使う
    try:
        branch = subprocess.run(['git', 'rev-parse', '--abbrev-ref', 'HEAD'], capture_output=True, text=True).stdout.strip()
        if len(info) > 1 and branch == info[1]:
            head = subprocess.run(['git', 'rev-parse', 'HEAD'], capture_output=True, text=True).stdout.strip() or head
    except OSError:
        pass
    return out.strip(), head


def judge(rows, head):
    """(状態, 行) を返す。状態: ok / failed / waiting。最新のコミットの行だけを見る。"""
    rows = [r for r in rows if not head or not r.get('commit_hash') or r['commit_hash'] == head] if rows else []
    if not rows:
        return 'waiting', None
    r = rows[-1]
    st = (r.get('status') or '').lower()
    if re.search(r'fail|error|cancel', st):
        return 'failed', r
    if st == 'deployed' and r.get('deployment_urls'):
        return 'ok', r
    return 'waiting', r


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('args', nargs='*', help='<PR番号> [記事のアドレス]（--stdin のときは [記事のアドレス]）')
    ap.add_argument('--stdin', action='store_true')
    ap.add_argument('--timeout', type=int, default=900)
    ap.add_argument('--interval', type=int, default=20)
    a = ap.parse_args()

    if a.stdin:
        pr, slug = None, (a.args[0] if a.args else '')
    else:
        if not a.args: ap.error('PR番号を指定してください')
        pr, slug = a.args[0], (a.args[1] if len(a.args) > 1 else '')
    if slug and not re.fullmatch(r'\d{8}-\d{2}', slug):
        die('記事のアドレスは 20261215-01 の形で指定してください')
    path = f'/blog/{slug}/' if slug else '/blog/'

    deadline = time.time() + a.timeout
    while True:
        if a.stdin:
            body, head = sys.stdin.read(), ''
        else:
            body, head = fetch(pr)
        rows = parse(body) if body else None
        state, row = judge(rows, head)
        if state == 'ok':
            print(row['deployment_urls'][0].rstrip('/') + path)
            return
        if state == 'failed':
            print(f'ビルドに失敗しました。ログ: {row.get("logs_link", "（Cloudflare のダッシュボード）")}', file=sys.stderr)
            sys.exit(3)
        if a.stdin or time.time() >= deadline:
            print('まだ確認用ページができていません（ビルド中）', file=sys.stderr)
            sys.exit(2)
        time.sleep(a.interval)


if __name__ == '__main__':
    main()
