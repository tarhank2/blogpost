---
title: About
summary: Who writes here and what this site is for.
---

I do vulnerability research: mostly memory-safety bugs in userland daemons and
operating-system kernels, some reverse engineering of closed-source binaries, and
the occasional detour into firmware.

Almost everything here was found inside a virtual machine that no longer exists.
I work from disposable guests, snapshot before every run, and roll back the moment
the state stops being interesting. Half
of this job is being able to go back to exactly the moment before the crash.

This site is where the long-form notes go: the write-ups that are too detailed for
a thread and too specific for a talk. Root-cause analyses, methodology notes, and
the occasional record of a dead end that still taught me something.

## Disclosure

Anything published here has gone through coordinated disclosure first. Reports go to
the vendor, the vendor gets the time its policy asks for, and the write-up lands
after a fix ships — or after the deadline passes with the vendor's knowledge.
Nothing on this site is a zero-day.

Where a post includes proof-of-concept code, it is the minimum needed to demonstrate
the root cause: a crash, a controlled write, an assertion. Weaponised chains stay
out.

## Contact

Reach me on GitHub. Happy to receive patches, corrections, and
"actually, that primitive doesn't work because…" — the last one especially.

## Colophon

Static HTML generated from Markdown by a ~300-line Python script. The only
JavaScript picks the front page's animation. No analytics, no fonts fetched from
anyone else's server. The source of each post is a plain `.md` file.
