# blog

Static security-research blog. Markdown in, minimal white-on-black HTML out.
The only JavaScript is a few lines that pick the home page's animation.

## Run

    python3 build.py --serve        # build + serve http://localhost:8000
    python3 build.py                # build only, into site/
    python3 build.py --serve 9000   # different port

The dev server rebuilds when a source file has changed, so editing a `.md` file and
reloading the browser is the whole workflow.

## Writing a post

Create `content/posts/YYYY-MM-DD-slug.md`:

```markdown
---
title: Mapping the Mach IPC attack surface
date: 2026-11-02
summary: One sentence shown on the index and in the feed.
tags: [macos, ipc, methodology]      # or an indented `- one per line` block
draft: false
---

Body text. Markdown with fenced code (syntax highlighted), tables, footnotes[^1],
`!!! note` admonitions, definition lists, and `{: .wide }` attribute lists.

## Headings become the table of contents

[^1]: Footnotes render at the bottom.
```

The date prefix in the filename is stripped from the URL, so this is served at
`/posts/slug/`. Set `slug:` in the frontmatter to override. `draft: true` keeps a
post out of the build entirely.

* Open a fence with ` ```cpp:path/to/file.cpp ` to print the path above the block.
* An image alone in a paragraph becomes a captioned figure.
* Files in `content/posts/YYYY-MM-DD-slug/` are copied next to the post.

Standalone pages go in `content/pages/`; each one is served at `/<slug>/` and is
listed automatically in the header nav.

## Home page animations

Each visit shows one of the animations in `static/art/`, or the lldb session, at
random. Add a name to the address to see a particular one: `/#neo`, `/#darksword`,
`/#lldb`. To remove one, delete its file. To change or add one, edit `art.py` and
run `python3 art.py`.

## Deploying to GitHub Pages

Push to `main` on GitHub, with **Settings > Pages > Source** set to **GitHub
Actions**. `.github/workflows/pages.yml` builds and publishes the site. It passes
the real address in as `SITE_URL`, so both `user.github.io` and
`user.github.io/repo` work with nothing to configure. To preview a build made for
another address:

    SITE_URL=https://user.github.io/repo python3 build.py

## Layout

    build.py          generator (stdlib + markdown)
    art.py            draws the animations into static/art/
    site.toml         title, tagline, author, base url, footer note
    content/posts/    one markdown file per post
    content/pages/    one markdown file per standalone page
    static/           copied verbatim to the site root (style.css lives here)
    .vendor/          pinned markdown + pygments, no global installs
    site/             build output; deleted and regenerated each build
