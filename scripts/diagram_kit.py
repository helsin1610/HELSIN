"""Tiny dependency-free SVG toolkit used to draw the project diagrams (ERD, UML, architecture).

Output is plain SVG; ``rasterize`` renders it to PNG with the system Edge through Playwright (needed only for DOCX/PPTX).
"""
from html import escape
from pathlib import Path

INK, PAPER, WINE, ROSE, SAGE, LINE, MUTED = '#24231f', '#f7f3ed', '#713e45', '#d8b6ad', '#a9ad94', '#cfc4b6', '#777168'
WHITE, SOFT, GOLD, BLUE = '#ffffff', '#efe7dc', '#a8793c', '#4a6b8a'
FONT = "'Segoe UI', Tahoma, Arial, sans-serif"


class Svg:
    def __init__(self, width, height, title=''):
        self.w, self.h, self.title, self.parts = width, height, title, []

    def add(self, markup):
        self.parts.append(markup)

    def rect(self, x, y, w, h, fill=WHITE, stroke=LINE, rx=6, sw=1.2, extra=''):
        self.add(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}" {extra}/>')

    def text(self, x, y, s, size=13, weight='400', fill=INK, anchor='start', rtl=False, family=FONT, extra=''):
        direction = ' direction="rtl" unicode-bidi="plaintext"' if rtl else ''
        self.add(f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}" '
                 f'font-family="{family}"{direction} {extra}>{escape(str(s))}</text>')

    def line(self, x1, y1, x2, y2, stroke=MUTED, sw=1.4, dash=None, marker=None):
        d = f' stroke-dasharray="{dash}"' if dash else ''
        m = f' marker-end="url(#{marker})"' if marker else ''
        self.add(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{stroke}" stroke-width="{sw}"{d}{m}/>')

    def path(self, d, stroke=MUTED, sw=1.4, fill='none', dash=None, marker=None, opacity=1):
        da = f' stroke-dasharray="{dash}"' if dash else ''
        m = f' marker-end="url(#{marker})"' if marker else ''
        self.add(f'<path d="{d}" stroke="{stroke}" stroke-width="{sw}" fill="{fill}" opacity="{opacity}"{da}{m}/>')

    def ellipse(self, cx, cy, rx, ry, fill=WHITE, stroke=WINE, sw=1.5):
        self.add(f'<ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx}" ry="{ry}" fill="{fill}" stroke="{stroke}" stroke-width="{sw}"/>')

    def actor(self, cx, y, label, color=WINE):
        self.add(f'<g stroke="{color}" stroke-width="2" fill="none"><circle cx="{cx}" cy="{y + 10}" r="10"/><line x1="{cx}" y1="{y + 20}" x2="{cx}" y2="{y + 52}"/>'
                 f'<line x1="{cx - 18}" y1="{y + 30}" x2="{cx + 18}" y2="{y + 30}"/><line x1="{cx}" y1="{y + 52}" x2="{cx - 14}" y2="{y + 76}"/>'
                 f'<line x1="{cx}" y1="{y + 52}" x2="{cx + 14}" y2="{y + 76}"/></g>')
        self.text(cx, y + 98, label, size=14, weight='600', anchor='middle', rtl=True)

    def render(self):
        defs = (f'<defs>'
                f'<marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{MUTED}"/></marker>'
                f'<marker id="arrow-wine" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{WINE}"/></marker>'
                f'<marker id="open-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" orient="auto-start-reverse"><path d="M1,1 L9,5 L1,9" fill="none" stroke="{MUTED}" stroke-width="1.5"/></marker>'
                f'<marker id="triangle" viewBox="0 0 12 12" refX="11" refY="6" markerWidth="11" markerHeight="11" orient="auto-start-reverse"><path d="M1,1 L11,6 L1,11 z" fill="{WHITE}" stroke="{MUTED}" stroke-width="1.4"/></marker>'
                f'</defs>')
        return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.w} {self.h}" width="{self.w}" height="{self.h}" role="img" aria-label="{escape(self.title)}">'
                f'<rect width="{self.w}" height="{self.h}" fill="{PAPER}"/>{defs}' + ''.join(self.parts) + '</svg>')

    def save(self, path):
        Path(path).write_text(self.render(), encoding='utf-8')


def crow_foot(svg, x, y, direction, color=WINE):
    """Many-end of a relationship: three prongs pointing at (x, y).  direction = +1 prongs open to the right, -1 to the left."""
    d = direction
    for dy in (-7, 0, 7):
        svg.line(x + d * 12, y + dy, x, y, stroke=color, sw=1.4)


def one_bar(svg, x, y, direction, color=WINE):
    d = direction
    svg.line(x + d * 9, y - 7, x + d * 9, y + 7, stroke=color, sw=1.6)
    svg.line(x + d * 14, y - 7, x + d * 14, y + 7, stroke=color, sw=1.6)


def rasterize(svg_paths, scale=2):
    """Render SVG files to PNG next to them using the system Edge (Playwright)."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = pw.chromium.launch(channel='msedge', headless=True)
        for svg_path in svg_paths:
            svg_path = Path(svg_path)
            markup = svg_path.read_text(encoding='utf-8')
            import re
            w, h = [float(v) for v in re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', markup).groups()]
            page = browser.new_page(viewport={'width': int(w), 'height': int(h)}, device_scale_factor=scale)
            page.set_content(f'<html><body style="margin:0;background:#f7f3ed">{markup}</body></html>')
            page.wait_for_timeout(250)
            page.screenshot(path=str(svg_path.with_suffix('.png')), clip={'x': 0, 'y': 0, 'width': w, 'height': h})
            page.close()
        browser.close()
