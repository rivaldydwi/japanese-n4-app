#!/usr/bin/env python3
"""Build the JLPT N4 flashcard page.

Run:    python3 build_flash.py [path/to/cards.json]
Reads   cards.json (never writes it).
Writes  flashcard.html next to this script: one self-contained file, data inlined.
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = Path('/home/ipal/projects/jlpt-n4-app/data/cards.json')
OUT = HERE / 'flashcard.html'
FIELDS = {
    'kanji': ('f', 'on', 'kun', 'm', 'w', 'wd'),
    'kata': ('f', 'r', 'm', 'p'),
    'bunpou': ('f', 'fm', 'm', 'ex', 'exid'),
}


def load_cards(path):
    cards = json.loads(path.read_text(encoding='utf-8'))
    counts = dict.fromkeys(FIELDS, 0)
    seen = set()
    for i, card in enumerate(cards):
        deck = card.get('d')
        if deck not in FIELDS:
            raise SystemExit(f"BUILD FAILED card {i}: unknown deck {deck!r}")
        missing = [k for k in FIELDS[deck] if k not in card]
        if missing or not card['f']:
            raise SystemExit(f"BUILD FAILED card {i} ({deck}): missing {missing or ['f']}")
        # progress is stored under the front text, so it must be unique within a deck
        if (deck, card['f']) in seen:
            raise SystemExit(f"BUILD FAILED card {i}: duplicate {deck} front {card['f']!r}")
        seen.add((deck, card['f']))
        counts[deck] += 1
    empty = [deck for deck, n in counts.items() if not n]
    if empty:
        raise SystemExit(f"BUILD FAILED: empty deck(s): {', '.join(empty)}")
    return cards, counts


CSS = """
*{box-sizing:border-box}
html{font-size:17px;color-scheme:light;-webkit-text-size-adjust:100%;text-size-adjust:100%}
body{margin:0 auto;max-width:44rem;padding:0 .75rem 2rem;font-size:1rem;line-height:1.6;color:#111;background:#fff;
 font-family:system-ui,-apple-system,"Hiragino Sans","Noto Sans CJK JP","Noto Sans JP","Yu Gothic",Meiryo,sans-serif;
 overflow-wrap:anywhere}
[hidden]{display:none!important}
p{margin:0}
button{min-height:44px;min-width:44px;padding:.4rem .6rem;font:inherit;line-height:1.3;color:#111;background:#fff;
 border:2px solid #bbb;border-radius:.45rem;touch-action:manipulation;cursor:pointer;
 transition:background-color 120ms,border-color 120ms}
header{position:sticky;top:0;z-index:1;background:#fff;border-bottom:1px solid #ccc;margin:0 -.75rem;padding:.5rem .75rem 0}
.tabs{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.4rem}
.tabs button{min-height:48px;padding:.3rem;font-size:.95rem}
.tabs button[aria-pressed="true"]{background:#14467a;border-color:#14467a;color:#fff;font-weight:700}
.status{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;column-gap:.75rem}
#progress{font-size:.85rem;color:#444}
.toggle{display:flex;align-items:center;gap:.45rem;min-height:44px;font-size:.85rem;cursor:pointer}
.toggle input{width:1.25rem;height:1.25rem;margin:0}
#warning{font-size:.8rem;color:#8a4b00;margin-top:.5rem}
#card{display:flex;flex-direction:column;align-items:center;justify-content:center;gap:.8rem;min-height:18rem;
 margin-top:.9rem;padding:1.25rem 1rem;text-align:center;border:2px solid #999;border-radius:.8rem;cursor:pointer;
 touch-action:manipulation;-webkit-user-select:none;user-select:none}
#card>*{max-width:100%}
.p-kanji{font-size:7.5rem;line-height:1.2}
.p-kata{font-size:min(2.8rem,calc((100vw - 5rem) / var(--n)));line-height:1.4}
.p-bunpou{font-size:1.6rem;line-height:1.5}
.reading{font-size:2.4rem;line-height:1.4}
.meaning{font-size:1.2rem}
.grey{font-size:.9rem;color:#666}
.yomi{display:grid;grid-template-columns:3rem minmax(0,1fr);gap:.35rem .6rem;width:100%;max-width:22rem;
 text-align:left;align-items:baseline}
.yomi b{font-size:.85rem;color:#666}
.yomi span{font-size:1.25rem}
.words{display:flex;flex-wrap:wrap;justify-content:center;gap:.4rem}
.words .chip{border:1px solid #999;border-radius:1rem;padding:.15rem .7rem;font-size:1.05rem;background:#fff;min-height:0}
.words .chip.on{background:#14467a;border-color:#14467a;color:#fff}
.chipinfo{margin:.35rem 0 0;text-align:center;font-size:.92rem;color:#444;min-height:1.2em}
.form{width:100%;background:#eee;border-radius:.4rem;padding:.5rem .6rem;font-size:.95rem}
.example{font-size:1.15rem;line-height:1.8}
#empty{margin-top:.9rem;padding:2rem 1rem;text-align:center;border:2px dashed #999;border-radius:.8rem}
#empty button{margin-top:1rem}
#actions{position:sticky;bottom:0;display:flex;gap:.6rem;background:#fff;padding:.6rem 0}
#actions button{flex:1;min-height:54px}
#hint{border-color:transparent;color:#14467a}
#again{border-color:#c62828;background:#fdecea}
#good{border-color:#2e7d32;background:#e8f5e9}
.tools{display:flex;flex-wrap:wrap;gap:.6rem;margin-top:1.25rem}
.tools button{flex:1 1 10rem;font-size:.9rem}
footer{border-top:1px solid #ccc;padding-top:1rem;margin-top:1.5rem}
footer a{display:flex;align-items:center;justify-content:center;min-height:48px;color:#14467a;
 border:1px solid #999;border-radius:.45rem;text-decoration:none}
"""

JS = """
(function () {
  'use strict';
  var DAY = 86400000;
  var INTERVALS = [1, 3, 7, 14, 30];  // days until due, indexed by Leitner box
  var KNOWN_BOX = 3;
  var NAMES = { kanji: 'Kanji', kata: 'Kata', bunpou: 'Bunpou' };
  var UI_KEY = 'jlpt-flash-ui-v1';

  var cards = { kanji: [], kata: [], bunpou: [] };
  JSON.parse(document.getElementById('data').textContent).forEach(function (c) { cards[c.d].push(c); });

  function $(id) { return document.getElementById(id); }
  function storageKey(deck) { return 'jlpt-flash-' + deck + '-v1'; }

  var persistent = true;  // false once storage fails; progress then lives in memory only
  function read(key) {
    var raw;
    try { raw = localStorage.getItem(key); } catch (e) { persistent = false; return undefined; }
    try {
      var value = JSON.parse(raw);
      return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
    } catch (e) { return {}; }
  }
  function write(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { persistent = false; }
  }

  var progress = { kanji: {}, kata: {}, bunpou: {} };
  function loadProgress() {
    Object.keys(progress).forEach(function (deck) {
      if (!persistent) return;
      var stored = read(storageKey(deck));
      if (stored) progress[deck] = stored;
    });
  }
  function record(card) {
    var r = progress[card.d][card.f];
    return r && Number.isInteger(r.b) && r.b >= 0 && r.b < INTERVALS.length && Number.isFinite(r.d) ? r : null;
  }

  var ui = { deck: 'kanji', all: false, cur: {} };
  (function () {
    var s = read(UI_KEY) || {};
    if (Object.keys(NAMES).indexOf(s.deck) !== -1) ui.deck = s.deck;
    ui.all = s.all === true;
    if (s.cur && typeof s.cur === 'object') ui.cur = s.cur;
  })();

  var queue = [], pos = 0, flipped = false, answeredAt = 0;

  function shuffle(list) {
    for (var i = list.length - 1; i > 0; i--) {
      var j = Math.floor(Math.random() * (i + 1));
      var t = list[i]; list[i] = list[j]; list[j] = t;
    }
    return list;
  }
  function indexOfFront(list, front) {
    for (var i = 0; i < list.length; i++) if (list[i].f === front) return i;
    return -1;
  }
  function buildQueue() {
    var list = cards[ui.deck], saved = ui.cur[ui.deck], now = Date.now();
    pos = 0;
    flipped = false;
    if (ui.all) {
      queue = list.slice();
      pos = Math.max(indexOfFront(queue, saved), 0);
      return;
    }
    var due = [], fresh = [];
    list.forEach(function (c) {
      var r = record(c);
      if (!r) fresh.push(c);
      else if (r.d <= now) due.push(c);
    });
    shuffle(due);
    shuffle(fresh);
    // keep the card that was on screen, without letting a new card jump ahead of due ones
    var group = due.length ? due : fresh;
    var at = indexOfFront(group, saved);
    if (at > 0) group.unshift(group.splice(at, 1)[0]);
    queue = due.concat(fresh);
  }
  function remember() {
    ui.cur[ui.deck] = queue[pos] ? queue[pos].f : undefined;
    write(UI_KEY, ui);
  }
  function restart() {
    buildQueue();
    remember();
    render();
  }

  function el(tag, cls, text, lang) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    if (lang) node.lang = lang;
    return node;
  }
  function front(card) {
    var node = el('p', 'p-' + card.d, card.f, 'ja');
    if (card.d === 'kata') node.style.setProperty('--n', Math.max(Array.from(card.f).length, 1));
    return [node];
  }
  function back(card) {
    if (card.d === 'kata') {
      var parts = [el('p', 'reading', card.r, 'ja'), el('p', 'meaning', card.m)];
      if (card.p) parts.push(el('p', 'grey', card.p));
      return parts;
    }
    if (card.d === 'kanji') {
      var yomi = el('div', 'yomi');
      yomi.append(el('b', '', 'on'), el('span', '', card.on || '—', 'ja'),
                  el('b', '', 'kun'), el('span', '', card.kun || '—', 'ja'));
      var words = el('div', 'words');
      var info = el('p', 'chipinfo');
      info.hidden = true;
      (card.wd || []).forEach(function (d) {
        var chip = el('button', 'chip', d.w, 'ja');
        chip.type = 'button';
        chip.addEventListener('click', function (ev) {
          ev.stopPropagation();  // a chip tap must not flip the card
          words.querySelectorAll('.chip.on').forEach(function (c) { c.classList.remove('on'); });
          chip.classList.add('on');
          info.hidden = false;
          info.textContent = d.w + ' — ' + (d.r || '?') + (d.m ? ' · ' + d.m : '');
        });
        words.append(chip);
      });
      return [yomi, el('p', 'meaning', card.m), words, info];
    }
    return [el('p', 'form', card.fm), el('p', 'meaning', card.m),
            el('p', 'example', card.ex, 'ja'), el('p', 'grey', card.exid)];
  }

  function formatDue(ms) {
    var d = new Date(ms);
    try {
      return d.toLocaleDateString('id-ID', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' }) +
        ' pukul ' + d.toLocaleTimeString('id-ID', { hour: '2-digit', minute: '2-digit' });
    } catch (e) { return d.toLocaleString(); }
  }
  function renderStatus() {
    var known = 0, due = 0, next = Infinity, now = Date.now();
    cards[ui.deck].forEach(function (c) {
      var r = record(c);
      if (!r) return;
      if (r.b >= KNOWN_BOX) known++;
      if (r.d <= now) due++;
      else next = Math.min(next, r.d);
    });
    $('progress').textContent = 'hafal ' + known + '/' + cards[ui.deck].length + ' · ulang hari ini ' + due;
    $('warning').hidden = persistent;
    return next;
  }
  function render() {
    var card = queue[pos];
    var next = renderStatus();
    document.querySelectorAll('[data-deck]').forEach(function (tab) {
      tab.setAttribute('aria-pressed', String(tab.getAttribute('data-deck') === ui.deck));
    });
    $('all').checked = ui.all;
    $('reset').textContent = 'Reset progres ' + NAMES[ui.deck];
    $('card').hidden = !card;
    $('actions').hidden = !card;
    $('empty').hidden = !!card;
    if (!card) {
      $('emptytext').textContent = 'Semua kartu ' + NAMES[ui.deck] + ' untuk hari ini sudah selesai.' +
        (next === Infinity ? '' : ' Jadwal ulang berikutnya: ' + formatDue(next) + '.');
      return;
    }
    $('card').replaceChildren.apply($('card'), flipped ? back(card) : front(card));
    $('hint').hidden = flipped;
    $('again').hidden = !flipped;
    $('good').hidden = !flipped;
  }

  function flip() {
    // a double tap on an answer button must not reveal the next card
    if (!queue[pos] || Date.now() - answeredAt < 300) return;
    flipped = !flipped;
    render();
  }
  function answer(known) {
    var card = queue[pos];
    if (!card || !flipped) return;
    var r = record(card);
    var box = known ? Math.min((r ? r.b : 0) + 1, INTERVALS.length - 1) : 0;
    progress[card.d][card.f] = { b: box, d: Date.now() + INTERVALS[box] * DAY };
    write(storageKey(card.d), progress[card.d]);
    flipped = false;
    answeredAt = Date.now();
    if (ui.all) {
      pos = (pos + 1) % queue.length;
    } else {
      queue.splice(pos, 1);
      if (!queue.length) buildQueue();  // picks up cards that fell due during the session
    }
    remember();
    render();
    window.scrollTo(0, 0);
  }

  document.querySelectorAll('[data-deck]').forEach(function (tab) {
    var deck = tab.getAttribute('data-deck');
    tab.textContent = NAMES[deck] + ' ' + cards[deck].length;
    tab.addEventListener('click', function () {
      ui.deck = deck;
      restart();
    });
  });
  $('all').addEventListener('change', function () {
    ui.all = this.checked;
    ui.cur = {};  // "Semua kartu" starts from the first card
    restart();
  });
  $('card').addEventListener('click', flip);
  $('card').addEventListener('keydown', function (ev) {
    if (ev.key !== 'Enter' && ev.key !== ' ') return;
    if (ev.target.closest && ev.target.closest('.words')) return;  // chips have their own action
    ev.preventDefault();
    flip();
  });
  $('hint').addEventListener('click', flip);
  $('again').addEventListener('click', function () { answer(false); });
  $('good').addEventListener('click', function () { answer(true); });
  $('studyall').addEventListener('click', function () {
    ui.all = true;
    ui.cur = {};
    restart();
  });
  $('shuffle').addEventListener('click', function () {
    delete ui.cur[ui.deck];
    buildQueue();
    if (ui.all) { shuffle(queue); pos = 0; }
    remember();
    render();
  });
  $('reset').addEventListener('click', function () {
    if (!confirm('Hapus semua progres ' + NAMES[ui.deck] + '?')) return;
    progress[ui.deck] = {};
    try { localStorage.removeItem(storageKey(ui.deck)); } catch (e) { persistent = false; }
    delete ui.cur[ui.deck];
    restart();
  });

  // coming back to an open tab: another tab may have saved, or more cards may be due
  function refresh() {
    if (document.visibilityState === 'hidden') return;
    loadProgress();
    if (ui.all || flipped) { renderStatus(); return; }
    restart();
  }
  document.addEventListener('visibilitychange', refresh);
  window.addEventListener('pageshow', function (ev) { if (ev.persisted) refresh(); });

  loadProgress();
  restart();
})();
"""

PAGE = """<!DOCTYPE html>
<html lang="id">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:,">
<title>Flashcard JLPT N4</title>
<style>__CSS__</style>
</head>
<body>
<header>
<nav class="tabs" aria-label="Pilih dek">
<button type="button" data-deck="kanji">Kanji</button>
<button type="button" data-deck="kata">Kata</button>
<button type="button" data-deck="bunpou">Bunpou</button>
</nav>
<div class="status">
<p id="progress"></p>
<label class="toggle"><input type="checkbox" id="all">Semua kartu</label>
</div>
</header>
<main>
<noscript><p>Halaman ini memerlukan JavaScript.</p></noscript>
<p id="warning" hidden>Progres tidak bisa disimpan di peramban ini dan akan hilang saat halaman ditutup.</p>
<div id="card" role="button" tabindex="0" aria-live="polite" hidden></div>
<div id="empty" hidden>
<p id="emptytext"></p>
<button type="button" id="studyall">Pelajari semua kartu</button>
</div>
<div id="actions" hidden>
<button type="button" id="hint">Lihat arti</button>
<button type="button" id="again" hidden>Ulangi</button>
<button type="button" id="good" hidden>Hafal</button>
</div>
<div class="tools">
<button type="button" id="shuffle">Acak ulang</button>
<button type="button" id="reset">Reset progres</button>
</div>
</main>
<footer><a href="index.html">Kembali ke daftar tes</a></footer>
<script type="application/json" id="data">__DATA__</script>
<script>__JS__</script>
</body>
</html>
"""


def render(cards):
    # "<" is escaped so no card text can close the script element early
    data = json.dumps(cards, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')
    return PAGE.replace('__CSS__', CSS).replace('__JS__', JS).replace('__DATA__', data)


def main():
    cards, counts = load_cards(Path(sys.argv[1]) if len(sys.argv) > 1 else DATA)
    OUT.write_text(render(cards), encoding='utf-8')
    size = OUT.stat().st_size
    print('inlined: ' + ', '.join(f'{deck}={n}' for deck, n in counts.items()) + f', total={len(cards)}')
    print(f'wrote {OUT} ({size} bytes, {size / 1024:.1f} KiB)')


if __name__ == '__main__':
    main()
