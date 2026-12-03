# docs/ — Mochi's project page

`index.html` is the Jaeger ecosystem's shared page (inline CSS and script, no
build step), filled for Mochi 5.2.0. Edit it here on `dev`; it reaches `main`
with a release.

## Publishing

The `gh-pages` branch holds a copy of this folder's `index.html`, `SITE.md` and
`.nojekyll` at its root, the same route Jaeger Agent and Jaeger Avatar use. To
publish, copy them there, commit and push. GitHub Pages must be turned on once
for the repository: Settings → Pages → Deploy from a branch → `gh-pages`,
folder `/`. The page is then at https://jonjenkins31.github.io/Mochi/ . On
December 2, 2026 the branch was pushed and that address answered 404: Pages had
not been turned on.

## What it claims

Every claim comes from `README.md`, `dev/docs/reality/STATUS.md`, `run.sh`,
`setup.sh` and `avatar.toml`. Working things are solid cards; things not done
are the dashed cards and are worded as in the README's "Not done" section. When
a claim stops being true, edit the page.
