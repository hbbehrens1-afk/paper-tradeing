#!/usr/bin/env python3
"""Build the public website (index.html at the repo root, served by GitHub Pages)
from the Claude board page (board/index.html).

Usage: python3 build_site.py
It keeps the board's own HTML, CSS and drawing code, drops the trading office,
and adds a small stand-in for the claude.ai page runtime (dash.calc, dash.draw,
dash.data, dash.onData) that reads the CSVs committed next to it: trades.csv,
daytrades.csv, hedges.csv, marks.csv and pnl_history.csv. Every run that opens,
closes or marks a trade pushes those CSVs, GitHub Pages republishes, and the
page re-reads them every 2 minutes while it is open. It never writes any CSV.
"""
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "board", "index.html")
OUT = os.path.join(HERE, "index.html")

HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>TinTinTrades | Paper options trading board</title>
<meta name="description" content="TinTinTrades: a live paper options trading board. Every day trade and swing trade, its thesis, and its P&amp;L, updated through the trading day. Paper trading only, no real money.">
<meta name="application-name" content="TinTinTrades">
<link rel="canonical" href="https://hbbehrens1-afk.github.io/paper-tradeing/">
<meta property="og:type" content="website">
<meta property="og:site_name" content="TinTinTrades">
<meta property="og:title" content="TinTinTrades">
<meta property="og:description" content="A live paper options trading board: every trade, its thesis and its P&amp;L. No real money.">
<meta property="og:url" content="https://hbbehrens1-afk.github.io/paper-tradeing/">
<meta name="twitter:card" content="summary">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"WebSite","name":"TinTinTrades","alternateName":["TinTin Trades","Tintintrades"],"url":"https://hbbehrens1-afk.github.io/paper-tradeing/","description":"A live paper options trading board. Paper trading only, no real money."}</script>
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Crect width='16' height='16' rx='3' fill='%23000'/%3E%3Cpath d='M2 12l4-4 3 2 5-6' stroke='%2322c55e' stroke-width='2' fill='none'/%3E%3C/svg%3E">
<script src="https://cdnjs.cloudflare.com/ajax/libs/d3/7.9.0/d3.min.js"></script>
<style>
  :root {
    --font-anthropic-sans: system-ui, -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    --font-anthropic-serif: Georgia, "Iowan Old Style", "Times New Roman", serif;
    --cds-font-size-caption: 12px; --cds-font-size-body: 14px; --cds-font-size-heading: 18px; --cds-font-size-title: 30px;
    --cds-font-weight-medium: 600;
    --cds-gap-xs: 4px; --cds-gap-sm: 8px; --cds-gap-md: 12px; --cds-gap-lg: 16px; --cds-gap-xl: 28px;
    --cds-pad-sm: 8px; --cds-pad-md: 12px; --cds-pad-lg: 18px; --cds-radius: 10px;
    --cds-shadow-popover: 0 6px 24px rgba(0,0,0,.5);
    color-scheme: dark;
  }
  html, body { margin: 0; background: #000; color: #f1f3f2; }
  body { font-family: var(--font-anthropic-sans); font-size: var(--cds-font-size-body); line-height: 1.5; }
  #dash-root { max-width: 1040px; margin: 0 auto; padding: 24px 16px 48px; box-sizing: border-box; }
  .site-foot { margin-top: 32px; color: #8f9895; font-size: 12px; }
  .site-foot a { color: #8f9895; }
  .dash-skeleton { opacity: .5; }
</style>
<script>
/* Stand-in for the claude.ai page runtime: same calls the board uses, backed by the repo's CSVs. */
(() => {
  const FILES = { trades: 'trades.csv', daytrades: 'daytrades.csv', hedges: 'hedges.csv', marks: 'marks.csv', history: 'pnl_history.csv' };
  const sets = {}, calcs = {}, draws = {}, mounted = new Map(), dataCbs = [];
  Object.keys(FILES).forEach((k) => { sets[k] = { status: 'loading', data: null }; });
  const val = (name) => {
    if (sets[name]) return sets[name];
    const c = calcs[name];
    if (!c) return { status: 'error', data: null };
    if (c.cache) return c.cache;
    const ins = c.inputs.map(val);
    if (ins.some((s) => s.status === 'error')) return (c.cache = { status: 'error', data: null });
    if (ins.some((s) => s.status !== 'ok')) return { status: 'loading', data: null };
    try { c.cache = { status: 'ok', data: c.fn(...ins.map((s) => s.data)) }; }
    catch (e) { console.error('calc ' + name, e); c.cache = { status: 'error', data: null }; }
    return c.cache;
  };
  const runDraw = (name) => {
    const d = draws[name];
    if (!d) return;
    document.querySelectorAll('[data-draw="' + name + '"]').forEach((el) => {
      try {
        if (typeof d === 'function') d(el);
        else {
          if (!mounted.has(el)) mounted.set(el, d.mount ? d.mount(el) : undefined);
          if (d.update) d.update(el, mounted.get(el));
        }
      } catch (e) { console.error('draw ' + name, e); }
    });
  };
  const redraw = () => {
    Object.values(calcs).forEach((c) => { c.cache = null; });
    Object.keys(draws).forEach(runDraw);
    dataCbs.forEach((cb) => { try { cb(); } catch (e) { console.error(e); } });
  };
  window.dash = {
    calc(name, spec) { calcs[name] = { inputs: spec.inputs || [], fn: spec.fn, cache: null }; },
    draw(name, fn) { if (fn) draws[name] = fn; if (document.readyState !== 'loading') runDraw(name); },
    data: val,
    onData(cb) { dataCbs.push(cb); },
    setLink() {},
  };
  const load = async () => {
    await Promise.all(Object.entries(FILES).map(async ([k, f]) => {
      try {
        const r = await fetch(f + '?t=' + Date.now(), { cache: 'no-store' });
        if (!r.ok) throw new Error(r.status);
        sets[k] = { status: 'ok', data: d3.csvParse(await r.text()) };
      } catch (e) { if (sets[k].status !== 'ok') sets[k] = { status: 'error', data: null }; }
    }));
    redraw();
    const stamp = document.getElementById('site-loaded');
    if (stamp) stamp.textContent = new Date().toLocaleString([], { weekday: 'short', hour: '2-digit', minute: '2-digit' });
  };
  document.addEventListener('DOMContentLoaded', () => { load(); setInterval(load, 120000); });
  document.addEventListener('visibilitychange', () => { if (!document.hidden) load(); });
})();
</script>
</head>
<body>
<div id="dash-root">
"""

FOOT = """
<p class="site-foot">Paper trading only: no real money, no broker. Data from the trade log in this repository, updated by every run that opens, closes or prices a trade (about every 30 minutes in market hours). Page last read the data at <span id="site-loaded">—</span>; it re-reads every 2 minutes.</p>
</div>
</body>
</html>
"""


def cut(s, start, end, include_end=True):
    i = s.index(start)
    j = s.index(end, i) + (len(end) if include_end else 0)
    return s[:i] + s[j:]


def main():
    s = open(SRC).read()
    s = s.replace('<meta name="dash-one-writer">\n', "")
    s = cut(s, '<nav class="dsk-nav"', "</nav>\n")
    s = cut(s, '<section id="office"', "\n</section>\n")
    # every script from the views/office switcher on belongs to the office
    i = s.index("/* Views: the board and the trading office.")
    s = s[:s.rfind("<script>", 0, i)].rstrip() + "\n"
    open(OUT, "w").write(HEAD + s + FOOT)
    print("wrote", OUT, len(HEAD + s + FOOT), "bytes")


if __name__ == "__main__":
    main()
