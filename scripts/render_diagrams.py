"""Render docs/diagrams/*.mmd to docs/diagrams/rendered/*.svg with a local Mermaid and Chromium.

    npm install --prefix .tools/mmd mermaid@11
    pip install playwright && playwright install chromium
    python scripts/render_diagrams.py

Set MERMAID_JS to use a mermaid.min.js from somewhere else.
"""
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SOURCES = ROOT / "docs" / "diagrams"
MERMAID_JS = Path(os.getenv("MERMAID_JS", ROOT / ".tools/mmd/node_modules/mermaid/dist/mermaid.min.js"))

# Plain SVG text rather than HTML labels, so the images render the same inside an <img> tag.
CONFIG = {"startOnLoad": False, "theme": "neutral", "htmlLabels": False,
          "flowchart": {"htmlLabels": False, "useMaxWidth": False, "nodeSpacing": 40, "rankSpacing": 40},
          "sequence": {"useMaxWidth": False},
          "fontFamily": "Segoe UI, Helvetica, Arial, sans-serif"}

RENDER = """async ([config, id, text]) => {
  mermaid.initialize(config);
  const { svg } = await mermaid.render(id, text);
  const box = document.createElement('div');
  box.innerHTML = svg;
  const node = box.firstElementChild;
  const [x, y, width, height] = node.getAttribute('viewBox').split(/\\s+/).map(Number);
  node.setAttribute('width', Math.ceil(width));
  node.setAttribute('height', Math.ceil(height));
  node.removeAttribute('style');
  const back = document.createElementNS('http://www.w3.org/2000/svg', 'rect');
  Object.entries({ x, y, width, height, fill: '#ffffff' }).forEach(([k, v]) => back.setAttribute(k, v));
  node.insertBefore(back, node.firstChild);
  return new XMLSerializer().serializeToString(node);
}"""


def main() -> int:
    if not MERMAID_JS.is_file():
        print(f"mermaid.min.js not found at {MERMAID_JS}", file=sys.stderr)
        return 1
    out = SOURCES / "rendered"
    out.mkdir(exist_ok=True)
    failed = 0
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content("<body></body>")
        page.add_script_tag(path=str(MERMAID_JS))
        for source in sorted(SOURCES.glob("*.mmd")):
            try:
                svg = page.evaluate(RENDER, [CONFIG, f"d-{source.stem}", source.read_text(encoding="utf-8")])
            except Exception as exc:  # noqa: BLE001 - report every broken diagram, not only the first
                failed += 1
                print(f"{source.name}: {str(exc).splitlines()[0]}", file=sys.stderr)
                continue
            (out / f"{source.stem}.svg").write_text(svg + "\n", encoding="utf-8", newline="\n")
            print(f"rendered {source.stem}.svg")
        browser.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
