#!/usr/bin/env python3
"""Static site generator for a security-research blog.

    python3 build.py                # build into site/
    python3 build.py --serve [port] # build, then serve on localhost:8000, rebuilding on change

Content lives in content/posts/*.md and content/pages/*.md, each with a small
frontmatter block delimited by '---'. Everything else is derived.
"""
import functools
import html
import json
import os
import re
import shutil
import subprocess
import sys
import threading
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from itertools import groupby
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "site"
sys.path.insert(0, str(ROOT / ".vendor"))

import markdown  # noqa: E402
from markdown.extensions.toc import TocExtension  # noqa: E402

CONF = dict(re.findall(r'^(\w+)\s*=\s*"(.*)"', (ROOT / "site.toml").read_text("utf-8"), re.M))
# SITE_URL is set by the deploy workflow. Its path, if any, prefixes every link,
# so the site also works under https://user.github.io/repo/.
CONF["url"] = os.environ.get("SITE_URL", CONF["url"]).rstrip("/")
BASE = urlsplit(CONF["url"]).path


def esc(text):
    return html.escape(str(text))


def write(relpath, text):
    path = OUT / relpath
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.suffix == ".html":
        text = re.sub(r'(<[a-z][^<>]*\s(?:href|src)=")/(?!/)', rf"\1{BASE}/", text)
    path.write_text(text, "utf-8")


# --------------------------------------------------------------------- markdown

# ```cpp:Source/dfg/DFGFixupPhase.cpp -> a plain ```cpp fence under a path label
LABELLED_FENCE = re.compile(r"^(`{3,}|~{3,})[ \t]*([\w+-]*)[ \t]*:[ \t]*(\S.*?)[ \t]*$", re.M)

# Compiler dumps (DFG IR and friends) have no pygments lexer, so blocks that
# come out of pygments untouched get this small one. Classes are pygments' own.
IR_TOKENS = re.compile(r"""
    (?P<c1>(?<!:)//[^\n]*)
  | (?P<nv>\bD@\d+|@\w+)                                      # nodes
  | (?P<nl>\b[Bb]lock\s\#?\d+|\bBB\#?\d+|\bbc\#\d+|(?<!\w)\#\d+)   # blocks, bytecode
  | (?P<nd>\b(?:MustGen|ClobbersExit|ExitInvalid)\b)          # flags worth noticing
  | (?P<nf>\b[A-Z]\w+(?=\()|\bJump\b)                         # operations
  | (?P<kt>\b(?:Int32|Int52|Double|Boolean|Bool|Untyped|Object|OtherObj|Other|Cell|Function|FinalObject|Array|String)\b)
  | (?P<nb>\b(?:loc|arg)\d+\b)                                # locals
  | (?P<m>\b0x[0-9a-fA-F]+\b|\b\d+(?:\.\d+)?\b)
  | (?P<o>->|\u2192)
""", re.X)
PLAIN_BLOCK = re.compile(
    r'(?<=<div class="codehilite"><pre><span></span><code>)[^<]*(?=</code></pre>)')


def highlight_ir(match):
    out, cursor, text = [], 0, html.unescape(match.group())
    for tok in IR_TOKENS.finditer(text):
        out.append(f'{esc(text[cursor:tok.start()])}<span class="{tok.lastgroup}">{esc(tok.group())}</span>')
        cursor = tok.end()
    return "".join(out) + esc(text[cursor:])


def figure(match):
    """A lone image becomes a <figure>, captioned from its title or alt text."""
    tag = match.group(1)
    caption = re.search(r'title="([^"]+)"', tag) or re.search(r'alt="([^"]+)"', tag)
    return f"<figure>{tag}{f'<figcaption>{caption.group(1)}</figcaption>' if caption else ''}</figure>"


def render_markdown(body):
    """Return (html, table-of-contents tokens)."""
    md = markdown.Markdown(
        extensions=["fenced_code", "codehilite", "tables", "footnotes", "attr_list",
                    "def_list", "admonition", "md_in_html", "smarty",
                    TocExtension(permalink="#", toc_depth="2-4")],
        extension_configs={"codehilite": {"guess_lang": False},
                           "footnotes": {"BACKLINK_TEXT": "^"}})
    body = LABELLED_FENCE.sub(
        lambda m: f'\n<div class="codelabel">{esc(m[3])}</div>\n\n{m[1]}{m[2]}', body)
    rendered = PLAIN_BLOCK.sub(highlight_ir, md.convert(body))
    return re.sub(r"<p>(<img [^>]*>)</p>", figure, rendered), md.toc_tokens


# ---------------------------------------------------------------- content model

def parse_frontmatter(raw):
    """`key: value` lines; lists are `[a, b]` or an indented block of `- item`."""
    if not raw.startswith("---") or "\n---" not in raw[3:]:
        return {}, raw
    head, _, body = raw[3:].partition("\n---")
    meta, key = {}, None
    for line in head.splitlines():
        item = re.match(r"\s*-\s+(\S.*)$", line)
        if item and key:
            if not isinstance(meta[key], list):
                meta[key] = []
            meta[key].append(item[1].strip().strip("\"'"))
        elif ":" in line:
            key, _, value = line.partition(":")
            key, value = key.strip().lower(), value.strip()
            if value.startswith("[") and value.endswith("]"):
                value = split_list(value[1:-1])
            meta[key] = value
    return meta, body


def split_list(text):
    return [v.strip() for v in text.split(",") if v.strip()]


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


class Doc:
    def __init__(self, path, prefix):
        meta, body = parse_frontmatter(path.read_text("utf-8"))
        self.assets = path.with_suffix("")    # optional folder that travels with a post
        self.slug = re.sub(r"^\d{4}-\d{2}-\d{2}-", "", meta.get("slug") or path.stem)
        self.url = f"{prefix}{self.slug}/"
        self.title = meta.get("title", self.slug)
        self.summary = meta.get("summary", "")
        tags = meta.get("tags", [])
        self.tags = split_list(tags) if isinstance(tags, str) else tags
        self.draft = meta.get("draft", "").lower() in ("true", "yes", "1")
        try:
            date = datetime.fromisoformat(meta.get("date", ""))
        except ValueError:
            date = datetime(1970, 1, 1)
        self.date = date.replace(tzinfo=timezone.utc)
        self.html, self.toc = render_markdown(body)
        self.words = len(re.findall(r"\w+", re.sub(r"<[^>]+>", " ", self.html)))


def collect(folder, prefix):
    return [Doc(path, prefix) for path in sorted((ROOT / "content" / folder).glob("*.md"))]


# -------------------------------------------------------------------- templates

def titled(name):
    return f"{name} \u2014 {CONF['title']}" if CONF["title"] else name


def plural(n):
    return f"{n} post{'' if n == 1 else 's'}"


def layout(pages, title, body, description=""):
    nav = "".join(f'<a href="{p.url}">{esc(p.title.lower())}</a>' for p in pages)
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(description)}">
<link rel="stylesheet" href="/style.css">
<link rel="alternate" type="application/atom+xml" href="/feed.xml" title="{esc(CONF['title'])}">
</head>
<body>
<a class="skip" href="#main">skip to content</a>
<header class="masthead">
  <a class="wordmark" href="/">{esc(CONF['title'] or 'tarhank2')}</a>
  <nav>{nav}<a href="/feed.xml">feed</a></nav>
  <hr>
</header>
<main id="main">
{body}
</main>
<footer class="colophon">
  <span>{esc(CONF['author'])}</span>
  <span>{esc(CONF['note'])}</span>
</footer>
</body>
</html>
"""


def taglinks(tags):
    links = "".join(f'<a class="tag" href="/tags/{slugify(t)}/">{esc(t)}</a>' for t in tags)
    return f'<div class="entry-tags">{links}</div>'


def post_list(posts, first):
    """Index rows, newest first, numbered down from `first`."""
    rows = "".join(f"""<li class="entry">
  <a class="entry-link" href="{p.url}">
    <span class="entry-mark"><span class="entry-no">{first - i:03d}</span><time class="chip" datetime="{p.date:%Y-%m-%d}">{p.date:%Y-%m-%d}</time></span>
    <span class="entry-title">{esc(p.title)}</span>
  </a>
  <p class="entry-summary">{esc(p.summary)}</p>
  {taglinks(p.tags)}
</li>""" for i, p in enumerate(posts))
    return f'<ul class="entries">{rows}</ul>'


# A real lldb session, trimmed: a Swift object is over-released, its slot is
# reclaimed, and the next release faults. A leading ! marks a highlighted line.
CRASH = """\
$ lldb -b -o run -- ./target
(lldb) run
Process 23768 launched: './target' (arm64)
Process 23768 stopped
!* thread #1, stop reason = EXC_BAD_ACCESS (code=1, address=0xfffffffffffffff3)
    frame #0: libswiftCore.dylib`_swift_release_dealloc + 48
libswiftCore.dylib`_swift_release_dealloc:
!->  0x18e898294 <+48>: ldr    x8, [x16, #-0x10]!
    0x18e898298 <+52>: mov    x20, x0
    0x18e89829c <+56>: movk   x16, #0xbbbf, lsl #48
    0x18e8982a0 <+60>: blraa  x8, x16
(lldb) x/4gx $x0
!0x1006112d0: 0x0000000000000003 0x4141414141414141
0x1006112e0: 0x4141414141414141 0x4141414141414141
(lldb) bt
  * frame #0: libswiftCore.dylib`_swift_release_dealloc + 48
    frame #1: libswiftCore.dylib`swift::RefCounts<...>::doDecrementSlow(...) + 168
    frame #2: target`finish(ref=(_value = 0x1006112d0)) at target.swift:26:9
    frame #3: target`main at target.swift:31:1
(lldb) \u2588"""


def render_crash():
    out = []
    for i, line in enumerate(CRASH.splitlines()):
        hot = line.startswith("!")
        text = re.sub(r"^(\$|\(lldb\))", r'<span class="ps">\1</span>', esc(line[hot:]))
        text = text.replace("\u2588", '<span class="cursor"></span>')
        out.append(f'<span class="ln{" hot" if hot else ""}" style="--i:{i}">{text}</span>')
    return f'<pre class="crash" aria-hidden="true">{"".join(out)}</pre>'


# Each visit shows one animation from static/art/ (see art.py) or the lldb
# session, at random. The session is in the page itself, so it is also what
# shows without JavaScript. /#neo asks for one by name.
PICK_ART = """<script>
(() => {
  const names = %s, asked = location.hash.slice(1);
  const pick = names.includes(asked) ? asked : names[Math.floor(Math.random() * names.length)];
  if (pick === "lldb") return;
  const hero = document.getElementById("hero"), lldb = hero.innerHTML;
  hero.innerHTML = '<div class="art"></div>';
  fetch("%s/art/" + pick + ".html")
    .then(r => r.ok ? r.text() : Promise.reject(r.status))
    .then(art => { hero.firstChild.innerHTML = art; })
    .catch(() => { hero.innerHTML = lldb; });
})();
</script>"""


def render_index(posts, pages):
    names = ["lldb"] + sorted(p.stem for p in (ROOT / "static" / "art").glob("*.html"))
    body = f'<section class="hero" id="hero">{render_crash()}</section>\n{PICK_ART % (json.dumps(names), BASE)}\n'
    number = len(posts)
    for year, group in groupby(posts, key=lambda p: p.date.year):
        group = list(group)
        body += (f'<section class="year"><h2 class="year-label">{year}'
                 f'<span class="year-count">{plural(len(group))}</span></h2>'
                 f'{post_list(group, number)}</section>')
        number -= len(group)
    return layout(pages, CONF["title"] or CONF["tagline"], body, CONF["tagline"])


def render_toc(tokens, depth=2):
    if not tokens or not depth:
        return ""
    items = "".join(
        f'<li><a href="#{t["id"]}">{esc(re.sub(r"<[^>]+>", "", t["name"]))}</a>'
        f'{render_toc(t["children"], depth - 1)}</li>' for t in tokens)
    return f"<ul>{items}</ul>"


def render_post(post, pages, older, newer):
    toc = render_toc(post.toc)
    aside = f'<aside class="toc"><h2>contents</h2>{toc}</aside>' if toc else ""
    # the end mark closes the argument, so it goes before any footnotes
    prose, notes, rest = post.html.partition('<div class="footnote">')
    neighbours = ""
    if older or not newer:
        url, title = (older.url, older.title) if older else ("/", "all posts")
        neighbours += f'<a class="prev" href="{url}"><span>$ cd ../</span>{esc(title)}</a>'
    if newer:
        neighbours += f'<a class="next" href="{newer.url}"><span>$ cd ./next</span>{esc(newer.title)}</a>'
    body = f"""<article class="post">
  <header class="post-head">
    <h1>{esc(post.title)}</h1>
    <div class="meta">
      <time class="chip" datetime="{post.date:%Y-%m-%d}">{f'{post.date:%d %b %Y}'.lower()}</time>
      <span>{post.words} words</span>
      <span>{max(1, round(post.words / 220))} min read</span>
    </div>
    {taglinks(post.tags)}
  </header>
  <div class="post-body">
    {aside}
    <div class="prose">{prose}<p class="endmark" aria-hidden="true">\u25a0</p>{notes}{rest}</div>
  </div>
</article>
<nav class="neighbours">{neighbours}</nav>"""
    return layout(pages, titled(post.title), body, post.summary)


def render_page(page, pages):
    body = f"""<article class="post page">
  <header class="post-head"><h1>{esc(page.title)}</h1></header>
  <div class="prose">{page.html}</div>
</article>"""
    return layout(pages, titled(page.title), body, page.summary)


def render_tag(tag, posts, pages):
    body = f"""<section class="hero">
  <p class="eyebrow">tag</p>
  <p class="lede">#{esc(tag)}</p>
  <p class="hero-note">{plural(len(posts))}</p>
</section>
<section class="year">{post_list(posts, len(posts))}</section>"""
    return layout(pages, titled("#" + tag), body)


def render_feed(posts):
    base = CONF["url"]
    updated = posts[0].date if posts else datetime.now(timezone.utc)
    entries = "".join(f"""  <entry>
    <title>{esc(p.title)}</title>
    <link href="{base}{p.url}"/>
    <id>{base}{p.url}</id>
    <updated>{p.date.isoformat()}</updated>
    <summary>{esc(p.summary)}</summary>
  </entry>
""" for p in posts)
    return f"""<?xml version="1.0" encoding="utf-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>{esc(CONF['title'] or CONF['tagline'])}</title>
  <subtitle>{esc(CONF['tagline'])}</subtitle>
  <link href="{base}/feed.xml" rel="self"/>
  <link href="{base}/"/>
  <id>{base}/</id>
  <updated>{updated.isoformat()}</updated>
  <author><name>{esc(CONF['author'])}</name></author>
{entries}</feed>
"""


# ------------------------------------------------------------------------ build

def build():
    posts = [p for p in collect("posts", "/posts/") if not p.draft]
    posts.sort(key=lambda p: p.date, reverse=True)
    pages = collect("pages", "/")

    if OUT.exists():
        shutil.rmtree(OUT)

    write("index.html", render_index(posts, pages))
    tags = {}
    for newer, post, older in zip([None] + posts, posts, posts[1:] + [None]):
        write(f"posts/{post.slug}/index.html", render_post(post, pages, older, newer))
        if post.assets.is_dir():
            shutil.copytree(post.assets, OUT / "posts" / post.slug, dirs_exist_ok=True)
        for tag in post.tags:
            tags.setdefault(slugify(tag), []).append(post)
    for page in pages:
        write(f"{page.slug}/index.html", render_page(page, pages))
    for tag, tagged in tags.items():
        write(f"tags/{tag}/index.html", render_tag(tag, tagged, pages))
    write("feed.xml", render_feed(posts))
    shutil.copytree(ROOT / "static", OUT, dirs_exist_ok=True)

    print(f"built {len(posts)} posts, {len(pages)} pages, {len(tags)} tags -> site/")


def sources_mtime():
    """Newest mtime across everything a build reads."""
    roots = [ROOT / name for name in ("content", "static", "site.toml", "build.py")]
    return max(p.stat().st_mtime for root in roots for p in [root, *root.rglob("*")] if p.exists())


class DevHandler(SimpleHTTPRequestHandler):
    """Serves site/, rebuilding on a page request when a source has changed."""
    lock = threading.Lock()
    built = None

    def do_GET(self):
        if re.search(r"(/|\.html)$", self.path.partition("?")[0]):
            with self.lock:
                mtime = sources_mtime()
                if mtime != DevHandler.built:
                    # a fresh process, so edits to build.py and site.toml apply too
                    subprocess.run([sys.executable, __file__], capture_output=True)
                    DevHandler.built = mtime
        super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, must-revalidate")
        super().end_headers()


def serve(port):
    print(f"serving http://localhost:{port}  (ctrl-c to stop)")
    handler = functools.partial(DevHandler, directory=str(OUT))
    ThreadingHTTPServer(("127.0.0.1", port), handler).serve_forever()


if __name__ == "__main__":
    build()
    if "--serve" in sys.argv:
        serve(next((int(arg) for arg in sys.argv[1:] if arg.isdigit()), 8000))
