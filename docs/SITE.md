# docs/ — Mochi's project page

`index.html` is the Jaeger ecosystem's shared page (inline CSS and script, no
build step), filled for Mochi 5.1.0. Edit it here on `dev`; it reaches `main`
with a release.

## Publishing

The page is served from this folder on the release branch, so the repository
needs no separate site branch. GitHub Pages must be turned on once: Settings →
Pages → Deploy from a branch → `main`, folder `/docs`. The page is then at
https://jonjenkins31.github.io/Mochi/ . On December 2, 2026 that address
answered 404: Pages had not been turned on.

## What it claims

Every claim comes from `README.md`, `dev/docs/reality/STATUS.md`, `run.sh`,
`setup.sh` and `avatar.toml`. Working things are solid cards; things not done
are the dashed cards and are worded as in the README's "Not done" section. When
a claim stops being true, edit the page.
