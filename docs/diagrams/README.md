# Diagrams

The architecture diagrams are drawn in [Mermaid](https://mermaid.js.org/) (a text format) and committed as static SVG images, so they display the same everywhere, including viewers that don't run Mermaid. Each `.mmd` file is the editable source; the `.svg` beside it is generated from it.

| Source | Image | Used in |
| --- | --- | --- |
| [`overview.mmd`](overview.mmd) | [`overview.svg`](overview.svg) | the root `README.md` ("How it works") |
| [`pipelines.mmd`](pipelines.mmd) | [`pipelines.svg`](pipelines.svg) | `pipelines/README.md` ("How the pipelines connect") |

## Editing a diagram

1. Edit the `.mmd` file. Preview it at [mermaid.live](https://mermaid.live/) if you like.
2. Re-render the SVG with the Mermaid command-line tool (needs Node.js), from this folder:

   ```bash
   npx -y @mermaid-js/mermaid-cli@11 -c mermaid-config.json -b white -i overview.mmd -o overview.svg
   ```

   `mermaid-config.json` turns off HTML labels so the SVG contains plain text: it then displays in any image viewer and stays readable by screen readers and search.
3. Commit the `.mmd` and the `.svg` together, and update the image's alt text in the README that shows it if the diagram's meaning changed.

When a pipeline is added, add it to `pipelines.mmd` (see `pipelines/LANDING.md`).
