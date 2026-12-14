from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from app.schemas.templates import PageMargins


class PdfExportError(RuntimeError):
    """Raised when Playwright Chromium PDF generation fails."""


def _render_html_to_pdf_sync(
    *,
    full_html: str,
    width_mm: float,
    height_mm: float,
    margins: PageMargins,
    footer_spacing_mm: float,
    show_page_numbers: bool,
) -> bytes:
    from playwright.sync_api import sync_playwright

    bottom_margin_mm = margins.bottom_mm + (footer_spacing_mm if show_page_numbers else 0.0)
    footer_template = (
        f'<div style="width:100%;font-size:8pt;color:#64748b;'
        f'font-family:Inter,Arial,sans-serif;text-align:right;'
        f'padding:0 {margins.right_mm}mm 3mm {margins.left_mm}mm;">'
        f'<span class="pageNumber"></span> / <span class="totalPages"></span>'
        f"</div>"
        if show_page_numbers
        else "<span></span>"
    )

    try:
        with sync_playwright() as p:
            browser = None
            launch_errors: list[str] = []
            for launch_kwargs in (
                {"headless": True},
                {"headless": True, "channel": "msedge"},
                {"headless": True, "channel": "chrome"},
            ):
                try:
                    browser = p.chromium.launch(**launch_kwargs)
                    break
                except Exception as launch_exc:
                    launch_errors.append(f"{launch_kwargs}: {launch_exc}")
            if browser is None:
                raise PdfExportError(
                    "Unable to launch a headless Chromium/Edge engine for PDF export: "
                    + "; ".join(launch_errors)
                )
            try:
                page = browser.new_page()
                page.set_content(full_html, wait_until="load")
                page.emulate_media(media="print")
                page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
                return page.pdf(
                    width=f"{width_mm}mm",
                    height=f"{height_mm}mm",
                    margin={
                        "top": f"{margins.top_mm}mm",
                        "right": f"{margins.right_mm}mm",
                        "bottom": f"{bottom_margin_mm}mm",
                        "left": f"{margins.left_mm}mm",
                    },
                    print_background=True,
                    prefer_css_page_size=False,
                    display_header_footer=show_page_numbers,
                    header_template="<span></span>",
                    footer_template=footer_template,
                )
            finally:
                browser.close()
    except Exception as exc:
        raise PdfExportError(f"Playwright PDF export failed: {exc}") from exc


def render_html_to_pdf_bytes(
    *,
    full_html: str,
    width_mm: float = 210.0,
    height_mm: float = 297.0,
    margins: PageMargins | None = None,
    footer_spacing_mm: float = 6.0,
    show_page_numbers: bool = True,
) -> bytes:
    """Render standalone HTML+CSS into a selectable-text A4/custom PDF using Playwright Chromium."""
    effective_margins = margins or PageMargins(
        top_mm=16.0, right_mm=18.0, bottom_mm=16.0, left_mm=18.0
    )
    # Run Playwright sync API inside a dedicated worker thread to avoid asyncio loop clashes.
    with ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(
            _render_html_to_pdf_sync,
            full_html=full_html,
            width_mm=width_mm,
            height_mm=height_mm,
            margins=effective_margins,
            footer_spacing_mm=footer_spacing_mm,
            show_page_numbers=show_page_numbers,
        )
        return future.result()
