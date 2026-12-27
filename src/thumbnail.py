"""1280x720 thumbnail from an HTML template."""
import base64
import html

from PIL import Image

from .config import FONTS, ROOT


def _data_uri(path, mime):
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode()}"


def render(headline, badge, hero, out_png, spiritual):
    from playwright.sync_api import sync_playwright

    faces = ""
    for family, pattern in (("Head", "Montserrat*.ttf"), ("Deva", "NotoSansDevanagari*.ttf")):
        found = sorted(FONTS.glob(pattern))
        if found:
            faces += f"@font-face{{font-family:'{family}';src:url({_data_uri(found[0], 'font/ttf')});font-weight:100 900}}"
    page_html = (ROOT / "templates" / "thumbnail.html").read_text(encoding="utf-8")
    for key, value in {
        "__FONTS__": faces,
        "__THEME__": "spiritual" if spiritual else "explainer",
        "__HERO__": _data_uri(hero, "image/png"),
        "__BADGE__": html.escape(badge),
        "__HEADLINE__": html.escape(headline),
    }.items():
        page_html = page_html.replace(key, value)

    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": 1280, "height": 720})
        page.set_content(page_html, wait_until="load")
        page.evaluate("document.fonts.ready")
        page.screenshot(path=str(out_png))
        browser.close()

    if out_png.stat().st_size > 1_900_000:  # YouTube limit is 2 MB
        jpg = out_png.with_suffix(".jpg")
        Image.open(out_png).convert("RGB").save(jpg, quality=90)
        return jpg
    return out_png
