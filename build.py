#!/usr/bin/env python3
"""Build phone-first quiz pages from the JLPT N4 mock papers.

Run from this directory:  python3 build.py
Reads  ../mock0N/soal.html and ../mock0N/kunci_dan_pembahasan.md (never writes them).
Writes mock0N.html and index.html next to this script.

Bullet rules in the answer key, beyond the plain "- 2 reason" form:
  "- 1 A、3 B：reason"   one clause naming several options: each gets the whole clause
  "- 1 A：x; 3 B：y"     clauses split at ; or . are separate: each option gets its own
  "- 1・2 A：reason"     both options get the clause
  "- text" (no number)  part of the item-level reason
"""
import html
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = HERE.parent
MOCKS = (1, 2, 3, 4)
N_SECTIONS = 11
N_ITEMS = 69
N_OPTS = 4


def fail(mock, where, msg):
    raise SystemExit(f"BUILD FAILED mock{mock:02d} {where}: {msg}")


# ---------------------------------------------------------------- soal.html

SOAL_TOKEN = re.compile(
    r'<!--.*?-->'
    r'|<h2[^>]*>(?P<h2>.*?)</h2>'
    r'|<h3[^>]*>(?P<h3>.*?)</h3>'
    r'|<p class="q"[^>]*>\s*<span class="num">(?P<num>.*?)</span>(?P<stem>.*?)</p>'
    r'\s*<p class="opts"[^>]*>(?P<opts>.*?)</p>'
    r'|<div class="(?P<cls>passage|notice)">(?P<block>.*?)</div>'
    r'|<div class="footer">.*?</div>',
    re.S,
)
SPAN = re.compile(r'<span[^>]*>(.*?)</span>', re.S)


def parse_options(mock, where, raw):
    if SPAN.sub('', raw).strip():
        fail(mock, where, "unexpected content between options")
    options = []
    for pos, text in enumerate(SPAN.findall(raw), 1):
        m = re.fullmatch(r'\s*([1-4])\s+(.*?)\s*', text, re.S)
        if not m or int(m.group(1)) != pos or '<span' in m.group(2):
            fail(mock, where, f"option {pos} is not in the '{pos}　text' form: {text!r}")
        options.append(m.group(2))
    return options


def parse_soal(mock, path):
    source = path.read_text(encoding='utf-8')
    title = re.search(r'<title>(.*?)</title>', source, re.S).group(1).strip()
    body = source[source.index('<h2'):source.index('</body>')]
    leftover = SOAL_TOKEN.sub('', body).strip()
    if leftover:
        fail(mock, "soal.html", f"unrecognised markup: {leftover[:120]!r}")

    sections, part = [], None
    for m in SOAL_TOKEN.finditer(body):
        if m.group('h2') is not None:
            part = m.group('h2').strip()
        elif m.group('h3') is not None:
            sections.append({'part': part, 'title': m.group('h3').strip(), 'nodes': []})
            part = None
        elif m.group('num') is not None or m.group('cls'):
            if not sections or part:
                fail(mock, "soal.html", "item or passage outside a 問題 section")
            sec = sections[-1]
            if m.group('cls'):
                if '<div' in m.group('block'):
                    fail(mock, f"問題{len(sections)}", "nested div in passage/notice")
                sec['nodes'].append(('block', m.group('cls'), m.group('block').strip('\n')))
                continue
            index = 1 + sum(n[0] == 'item' for n in sec['nodes'])
            where = f"問題{len(sections)} item {index}"
            stem = m.group('stem').strip()
            if '<p' in stem:
                fail(mock, where, "stem without its own options paragraph")
            sec['nodes'].append(('item', {
                'num': m.group('num').strip(),
                'stem': stem,
                'options': parse_options(mock, where, m.group('opts')),
            }))
    for s, sec in enumerate(sections, 1):
        if not sec['nodes'] or sec['nodes'][-1][0] != 'item':
            fail(mock, f"問題{s}", "section is empty or ends with a passage that has no item")
    return title, sections


# ---------------------------------------------------------------- kunci .md

def parse_answer_list(mock, text):
    m = re.search(r'^## 解答一覧\s*\n(.*?)(?=^---|^## )', text, re.S | re.M)
    if not m:
        fail(mock, "kunci", "no 解答一覧 section")
    sections = []
    for line in m.group(1).splitlines():
        if line.startswith('- 問題'):
            pairs = re.findall(r'(?:\(\d+\)|(?<![\d(])\d+)=(\d+)', line)
            sections.append([int(a) for a in pairs])
    return sections


def parse_explanations(mock, text):
    """Return a list of sections (in file order), each a list of raw items."""
    sections, key, item = [], None, None

    def new_item(line):
        if '→' not in line:
            fail(mock, f"問題{key}", f"item header without →: {line!r}")
        answer_line = line.rsplit('→', 1)[1].replace('**', '').strip()
        if not re.match(r'[1-4](\s|$)', answer_line):
            fail(mock, f"問題{key}", f"item header without an answer 1-4: {line!r}")
        entry = {'answer_line': answer_line, 'reason': [], 'bullets': []}
        sections[-1].append(entry)
        return entry

    for line in text.splitlines():
        line = line.rstrip()
        heading = re.match(r'### 問題(\d+)(-\d+)?', line)
        if heading:
            if heading.group(1) != key:
                key = heading.group(1)
                sections.append([])
            # 読解 sections use one "### 問題N-K → ans" heading per item
            item = new_item(line) if heading.group(2) else None
        elif line.startswith('#') or line == '---':
            key, item = None, None
        elif key is None or not line:
            continue
        elif re.match(r'\*\*(\d+\.|\(\d+\))', line):
            item = new_item(line)
        elif item is None:
            fail(mock, f"問題{key}", f"text before the first item: {line!r}")
        elif line.startswith('- '):
            item['bullets'].append(line[2:].strip())
        elif item['bullets']:
            fail(mock, f"問題{key}", f"unexpected text after bullets: {line!r}")
        else:
            item['reason'].append(line.strip())
    return sections


LEAD = re.compile(r'([1-4])(?:・([1-4]))?[ 　]+')
CLAUSE_BREAK = re.compile(r'(?<=[;.。])\s*(?=[1-4](?:・[1-4])?[ 　])')
LIST_REF = re.compile(r'[,、／]\s*([1-4])(?=[ 　])')


def split_bullets(mock, where, bullets, answer):
    """Return ({option: reason}, [unnumbered notes], {options explained by a shared clause})."""
    reasons, notes, shared = {}, [], set()
    for bullet in bullets:
        if not LEAD.match(bullet):
            notes.append(bullet)
            continue
        for clause in CLAUSE_BREAK.split(bullet):
            clause = clause.strip().rstrip(';').strip()
            lead = LEAD.match(clause)
            if not lead:
                fail(mock, where, f"cannot read bullet clause: {clause!r}")
            named = [int(d) for d in lead.groups() if d]
            named += [int(d) for d in LIST_REF.findall(clause)]
            if answer in named:
                fail(mock, where, f"wrong-option bullet names the correct answer: {clause!r}")
            if len(set(named)) != len(named):
                fail(mock, where, f"option named twice in one clause: {clause!r}")
            text = clause[lead.end():].strip() if len(named) == 1 else clause
            for n in named:
                reasons[n] = f"{reasons[n]} {text}" if n in reasons else text
                if len(named) > 1:
                    shared.add(n)
    return reasons, notes, shared


# ---------------------------------------------------------------- merge

def load_mock(mock):
    folder = SRC / f"mock{mock:02d}"
    title, sections = parse_soal(mock, folder / "soal.html")
    kunci = (folder / "kunci_dan_pembahasan.md").read_text(encoding='utf-8')
    answers = parse_answer_list(mock, kunci)
    explanations = parse_explanations(mock, kunci)
    for name, found in (("soal", sections), ("解答一覧", answers), ("解説", explanations)):
        if len(found) != N_SECTIONS:
            fail(mock, name, f"expected {N_SECTIONS} 問題 sections, found {len(found)}")

    items = []
    for s, (sec, keys, expls) in enumerate(zip(sections, answers, explanations), 1):
        sec_items = [n[1] for n in sec['nodes'] if n[0] == 'item']
        if not len(sec_items) == len(keys) == len(expls):
            fail(mock, f"問題{s}", f"item count differs: soal {len(sec_items)}, "
                                   f"解答一覧 {len(keys)}, 解説 {len(expls)}")
        for k, (item, answer, expl) in enumerate(zip(sec_items, keys, expls), 1):
            where = f"問題{s} item {k}"
            if len(item['options']) != N_OPTS:
                fail(mock, where, f"expected {N_OPTS} options, found {len(item['options'])}")
            if answer not in range(1, N_OPTS + 1) or answer > len(item['options']):
                fail(mock, where, f"answer {answer} is outside the option range")
            if int(expl['answer_line'][0]) != answer:
                fail(mock, where, f"解答一覧 says {answer}, 解説 says {expl['answer_line']!r}")
            reasons, notes, shared = split_bullets(mock, where, expl['bullets'], answer)
            item.update(answer=answer, answer_line=expl['answer_line'],
                        reason=expl['reason'] + notes, why=reasons, shared=shared,
                        section=s, index=len(items))
            items.append(item)
    if len(items) != N_ITEMS:
        fail(mock, "total", f"expected {N_ITEMS} items, found {len(items)}")
    return {'n': mock, 'title': title, 'sections': sections, 'items': items}


# ---------------------------------------------------------------- HTML

def inline_md(mock, text):
    out = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', html.escape(text, quote=False))
    if '**' in out:
        fail(mock, "kunci", f"unbalanced bold: {text!r}")
    return out


def paragraphs(mock, lines):
    return ''.join(f'<p>{inline_md(mock, line)}</p>' for line in lines)


def render_item(mock, item):
    out = [f'<article class="item" data-i="{item["index"]}" data-a="{item["answer"]}">',
           f'<div class="stem"><span class="num">{item["num"]}</span>'
           f'<div class="stemtext">{item["stem"]}</div></div>',
           '<p class="tried" lang="id" hidden>sudah dicoba</p>']
    for n, text in enumerate(item['options'], 1):
        out.append(f'<div class="opt"><button type="button" data-n="{n}">'
                   f'<span>{n}　{text}</span><span class="mark"></span></button>')
        if n != item['answer']:
            if n in item['why']:
                out.append(f'<div class="why" hidden><p>{inline_md(mock, item["why"][n])}</p></div>')
            elif item['reason']:
                out.append(f'<div class="why" hidden>{paragraphs(mock, item["reason"])}</div>')
        out.append('</div>')
    out.append(f'<div class="expl" hidden><p class="ans">→ {inline_md(mock, item["answer_line"])}</p>'
               f'{paragraphs(mock, item["reason"])}</div></article>')
    return '\n'.join(out)


CSS = """
*{box-sizing:border-box}
html{color-scheme:light;-webkit-text-size-adjust:100%;text-size-adjust:100%}
body{margin:0 auto;max-width:40rem;padding:0 .75rem 2rem;font-size:17px;line-height:1.8;color:#111;background:#fff;
 font-family:system-ui,-apple-system,"Hiragino Sans","Noto Sans CJK JP","Noto Sans JP","Yu Gothic",Meiryo,sans-serif;
 overflow-wrap:anywhere}
[hidden]{display:none!important}
p{margin:0 0 .4rem}
a{color:#14467a}
header.bar{position:sticky;top:0;z-index:1;background:#fff;border-bottom:1px solid #ccc;margin:0 -.75rem;padding:.25rem .75rem}
.barrow{display:flex;align-items:center;gap:.5rem}
.bartitle{flex:1;min-width:0;font-size:.78rem;line-height:1.4}
.score{font-size:.82rem;border:1px solid #999;border-radius:1rem;padding:.1rem .6rem;white-space:nowrap}
#reset{min-height:44px;min-width:44px;padding:0 .7rem;font:inherit;font-size:.82rem;background:#fff;color:#111;
 border:1px solid #999;border-radius:.4rem}
nav.chips{display:flex;gap:.35rem;overflow-x:auto;padding:.25rem 0}
nav.chips a{flex:none;display:flex;align-items:center;justify-content:center;min-height:44px;min-width:44px;
 padding:0 .6rem;font-size:.82rem;text-decoration:none;color:#111;border:1px solid #bbb;border-radius:.4rem}
h2{font-size:1.05rem;border-bottom:2px solid #111;margin:1.75rem 0 .5rem;padding-bottom:.2rem}
section{scroll-margin-top:7.5rem}
h3{font-size:.95rem;background:#eee;border-left:3px solid #111;padding:.5rem .6rem;margin:1.25rem 0 .75rem}
.passage,.notice{border:1px solid #888;border-radius:.3rem;padding:.75rem .85rem;margin:1rem 0;line-height:1.95}
.passage p{text-indent:1em}
.notice h4{margin:0 0 .5rem;font-size:1rem;text-align:center}
.notice ul{margin:0;padding-left:1.2rem}
.small{font-size:.85rem;color:#444}
.item{margin:0 0 1.75rem}
.stem{display:flex;gap:.6rem;margin-bottom:.5rem}
.num{flex:none;min-width:1.5rem;font-weight:700}
.stemtext{flex:1;min-width:0}
u{text-decoration-thickness:1px;text-underline-offset:4px}
.blank{display:inline-block;min-width:3em;border-bottom:1px solid #111}
.star{display:inline-block;border:1px solid #111;padding:0 .3em;font-size:.8em;line-height:1.4}
.tried{font-size:.78rem;color:#8a4b00}
.opt{margin-bottom:.45rem}
.opt button{display:flex;align-items:center;justify-content:space-between;gap:.5rem;width:100%;min-height:48px;
 padding:.45rem .75rem;font:inherit;line-height:1.6;text-align:left;color:#111;-webkit-text-fill-color:#111;
 background:#fff;border:2px solid #bbb;border-radius:.45rem;opacity:1;touch-action:manipulation;
 transition:background-color 120ms,border-color 120ms}
.mark{flex:none;font-weight:700}
.opt button.wrong{border-color:#c62828;background:#fdecea}
.opt button.right{border-color:#2e7d32;background:#e8f5e9}
.why{font-size:.86rem;color:#555;line-height:1.7;margin:.3rem 0 .6rem 1.25rem}
.expl{font-size:.92rem;line-height:1.75;border-left:3px solid #2e7d32;padding:.2rem 0 .2rem .75rem;margin-top:.6rem}
.ans{font-weight:700}
footer{display:flex;flex-wrap:wrap;gap:.5rem;border-top:1px solid #ccc;padding-top:1rem;margin-top:2rem}
footer a,.card{border:1px solid #999;border-radius:.45rem;text-decoration:none}
footer a{flex:1;display:flex;align-items:center;justify-content:center;min-height:48px;padding:0 .5rem}
h1{font-size:1.2rem;margin:1.25rem 0 .5rem}
.card{display:flex;justify-content:space-between;align-items:center;gap:.75rem;min-height:64px;padding:.5rem .9rem;
 margin:.75rem 0;color:#111}
.card strong{font-size:1.15rem}
"""

QUIZ_JS = """
(function () {
  var KEY = document.body.getAttribute('data-key');
  var items = document.querySelectorAll('.item');
  var state = load();

  function load() {
    try {
      var s = JSON.parse(localStorage.getItem(KEY));
      if (s && typeof s === 'object') return s;
    } catch (e) {}
    return {};
  }
  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {}
  }
  function get(i) {
    var s = state[i] || {};
    return { wrong: Array.isArray(s.wrong) ? s.wrong : [], solved: s.solved === true };
  }
  function paint(el) {
    var st = get(el.getAttribute('data-i'));
    var answer = Number(el.getAttribute('data-a'));
    el.querySelectorAll('button[data-n]').forEach(function (btn) {
      var n = Number(btn.getAttribute('data-n'));
      var wrong = st.wrong.indexOf(n) !== -1;
      var right = st.solved && n === answer;
      btn.classList.toggle('wrong', wrong);
      btn.classList.toggle('right', right);
      btn.disabled = wrong || st.solved;
      btn.querySelector('.mark').textContent = right ? '✓' : wrong ? '✗' : '';
      var why = btn.parentNode.querySelector('.why');
      if (why) why.hidden = !wrong;
    });
    el.querySelector('.expl').hidden = !st.solved;
    el.querySelector('.tried').hidden = !st.wrong.length;
  }
  function render() {
    var score = 0;
    items.forEach(function (el) {
      paint(el);
      var st = get(el.getAttribute('data-i'));
      if (st.solved && !st.wrong.length) score++;
    });
    document.getElementById('score').textContent = 'benar ' + score + '/' + items.length;
  }

  document.querySelector('main').addEventListener('click', function (ev) {
    var btn = ev.target.closest('button[data-n]');
    if (!btn || btn.disabled) return;
    var el = btn.closest('.item');
    var i = el.getAttribute('data-i');
    var n = Number(btn.getAttribute('data-n'));
    var st = get(i);
    if (st.solved) return;
    if (n === Number(el.getAttribute('data-a'))) st.solved = true;
    else if (st.wrong.indexOf(n) === -1) st.wrong.push(n);
    state[i] = st;
    save();
    render();
  });
  document.getElementById('reset').addEventListener('click', function () {
    if (!confirm('Hapus semua jawaban untuk tes ini?')) return;
    state = {};
    try { localStorage.removeItem(KEY); } catch (e) {}
    render();
  });
  // coming back with the Back button can restore a stale page
  window.addEventListener('pageshow', function (ev) {
    if (ev.persisted) { state = load(); render(); }
  });
  render();
})();
"""

INDEX_JS = """
(function () {
  function render() {
    document.querySelectorAll('.card').forEach(function (card) {
      var score = 0;
      try {
        var s = JSON.parse(localStorage.getItem(card.getAttribute('data-key'))) || {};
        Object.keys(s).forEach(function (i) {
          if (s[i] && s[i].solved === true && Array.isArray(s[i].wrong) && !s[i].wrong.length) score++;
        });
      } catch (e) {}
      card.querySelector('.progress').textContent = score + '/' + card.getAttribute('data-total') + ' benar';
    });
  }
  window.addEventListener('pageshow', render);
  render();
})();
"""


def storage_key(n):
    return f"jlpt-n4-mock{n:02d}-v1"


FLASH_CSS = """
.flash{display:block;min-height:64px;padding:.75rem .9rem;margin:.75rem 0 1.25rem;border-radius:.45rem;
 background:#14467a;color:#fff;text-decoration:none}
.flash strong{display:block;font-size:1.15rem}
.flash span{display:block;font-size:.88rem;line-height:1.5}
"""

FLASH_LINK = '<a class="flash" href="flashcard.html"><strong>Flashcard Kanji, Kotoba, Bunpou</strong><span>169 kanji, 630 kata, 124 pola kalimat - ketuk kartu untuk membalik.</span></a>'


def page(title, body, script, body_attrs='', extra_css=''):
    return f"""<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:,">
<title>{title}</title>
<style>{CSS}{extra_css}</style>
</head>
<body{body_attrs}>
{body}
<script>{script}</script>
</body>
</html>
"""


def render_mock(data):
    n = data['n']
    chips = ''.join(f'<a href="#m{s}">問題{s}</a>' for s in range(1, N_SECTIONS + 1))
    main = []
    for s, sec in enumerate(data['sections'], 1):
        if sec['part']:
            main.append(f'<h2>{sec["part"]}</h2>')
        main.append(f'<section id="m{s}">\n<h3>{sec["title"]}</h3>')
        for node in sec['nodes']:
            if node[0] == 'block':
                main.append(f'<div class="{node[1]}">\n{node[2]}\n</div>')
            else:
                main.append(render_item(n, node[1]))
        main.append('</section>')
    following = n % len(MOCKS) + 1
    body = f"""<header class="bar">
<div class="barrow"><span class="bartitle" lang="ja">{data['title']}</span>
<span class="score" id="score">benar 0/{N_ITEMS}</span>
<button type="button" id="reset">Reset</button></div>
<nav class="chips" lang="ja">{chips}</nav>
</header>
<main lang="ja">
{chr(10).join(main)}
</main>
<footer><a href="index.html">Daftar tes</a><a href="mock{following:02d}.html">Lanjut ke 第{following}回</a></footer>"""
    return page(data['title'], body, QUIZ_JS, f' data-key="{storage_key(n)}"')


def render_index(mocks):
    cards = '\n'.join(
        f'<a class="card" href="mock{d["n"]:02d}.html" data-key="{storage_key(d["n"])}" '
        f'data-total="{N_ITEMS}"><strong lang="ja">第{d["n"]}回</strong>'
        f'<span class="progress">0/{N_ITEMS} benar</span></a>'
        for d in mocks)
    body = f"""<main>
<h1>Latihan <span lang="ja">JLPT N4 模擬試験</span></h1>
{FLASH_LINK}
<p>Ketuk jawaban: kalau salah muncul alasannya dan bisa coba lagi, kalau benar muncul penjelasan; skor hanya menghitung yang benar pada ketukan pertama.</p>
{cards}
</main>"""
    return page('Latihan JLPT N4', body, INDEX_JS, extra_css=FLASH_CSS)


# ---------------------------------------------------------------- report

def label(item):
    return f"問題{item['section']} no.{item['num']}"


def report(data):
    items = data['items']
    missing = [(i, [n for n in range(1, N_OPTS + 1) if n != i['answer'] and n not in i['why']])
               for i in items]
    missing = [(i, m) for i, m in missing if m]
    no_reason = [i for i in items if not i['reason']]
    shared = [i for i in items if i['shared']]
    four = sum(len(i['options']) == N_OPTS for i in items)
    assert len(items) == N_ITEMS and four == N_ITEMS
    print(f"mock{data['n']:02d}: items={len(items)} with_{N_OPTS}_options={four} "
          f"all_3_wrong_reasons={len(items) - len(missing)} "
          f"missing_option_reason={len(missing)} missing_item_reason={len(no_reason)} "
          f"using_shared_bullet={len(shared)}")
    for item, opts in missing:
        print(f"    no reason for option {','.join(map(str, opts))}: {label(item)}")
    for name, group in (("no item-level reason", no_reason), ("shared-bullet reason", shared)):
        if group:
            print(f"    {name}: {', '.join(label(i) for i in group)}")


def main():
    mocks = [load_mock(n) for n in MOCKS]  # parse everything before writing anything
    pages = {f"mock{d['n']:02d}.html": render_mock(d) for d in mocks}
    pages["index.html"] = render_index(mocks)
    for name, content in pages.items():
        (HERE / name).write_text(content, encoding='utf-8')
    for data in mocks:
        report(data)
    print(f"OK: every mock has {N_ITEMS} items with {N_OPTS} options each. "
          f"Wrote {', '.join(pages)}")


if __name__ == '__main__':
    main()
