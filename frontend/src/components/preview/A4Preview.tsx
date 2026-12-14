import {
  ChevronLeft,
  ChevronRight,
  Columns2,
  FileText,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import type { RenderedResumePreview } from "../../api/types";

interface A4PreviewProps {
  preview: RenderedResumePreview | null;
  isLoading: boolean;
  error?: string | null;
  interactive?: boolean;
  selectedSectionId?: string | null;
  selectedElementId?: string | null;
  onSelectSection?: (sectionId: string) => void;
  onSelectElement?: (sectionId: string, elementId: string) => void;
  onInlineEditElement?: (
    sectionId: string,
    elementId: string,
    field: string,
    value: string,
    bulletIndex?: number
  ) => void;
  onInlineEditSectionTitle?: (sectionId: string, title: string) => void;
}

interface PaginatedPage {
  includeHeader: boolean;
  fragments: string[];
}

function measureOuterHeight(el: HTMLElement | null): number {
  if (!el) return 0;
  const rect = el.getBoundingClientRect();
  const win = el.ownerDocument.defaultView;
  if (!win) return rect.height;
  const style = win.getComputedStyle(el);
  const mt = parseFloat(style.marginTop || "0") || 0;
  const mb = parseFloat(style.marginBottom || "0") || 0;
  return rect.height + mt + mb;
}

export function A4Preview({
  preview,
  isLoading,
  error,
  interactive = false,
  selectedSectionId = null,
  selectedElementId = null,
  onSelectSection,
  onSelectElement,
  onInlineEditElement,
  onInlineEditSectionTitle,
}: A4PreviewProps) {
  const [zoom, setZoom] = useState<number>(0.75);
  const [viewMode, setViewMode] = useState<"all" | "single">("all");
  const [currentPage, setCurrentPage] = useState<number>(0);
  const [pages, setPages] = useState<PaginatedPage[]>([]);
  const [overflowNotice, setOverflowNotice] = useState<string | null>(null);
  const measureIframeRef = useRef<HTMLIFrameElement | null>(null);
  const pageIframeRefs = useRef<Map<number, HTMLIFrameElement>>(new Map());

  const contentWidthMm = useMemo(() => {
    if (!preview) return 172;
    const printableW = Math.max(
      40,
      preview.width_mm - preview.margins.left_mm - preview.margins.right_mm
    );
    if (preview.content_width_mm !== null && preview.content_width_mm !== undefined) {
      return Math.min(printableW, Math.max(40, preview.content_width_mm));
    }
    return printableW;
  }, [preview]);

  const measureSrcDoc = useMemo(() => {
    if (!preview) return "";
    const unitsHtml = preview.units
      .map(
        (u, idx) =>
          `<div class="tcv-measure-unit" data-idx="${idx}">${u.html}</div>`
      )
      .join("");
    return `<!doctype html>
<html lang="${preview.language}">
<head>
  <meta charset="UTF-8" />
  <style>
    ${preview.css}
    html, body { margin: 0; padding: 0; background: #fff; }
  </style>
</head>
<body class="tcv-doc tcv-template-${preview.template_id}">
  <div id="tcv-mm-ruler" style="width:100mm;height:100mm;position:absolute;left:-9999px;top:0;visibility:hidden;"></div>
  <div style="width:${contentWidthMm}mm;">
    <div id="tcv-measure-header">${preview.header_html}</div>
    ${unitsHtml}
  </div>
</body>
</html>`;
  }, [preview, contentWidthMm]);

  const computePagination = () => {
    if (!preview) {
      setPages([]);
      setOverflowNotice(null);
      return;
    }
    const iframe = measureIframeRef.current;
    const doc = iframe?.contentDocument;
    if (!doc) {
      setPages([
        { includeHeader: true, fragments: preview.units.map((u) => u.html) },
      ]);
      return;
    }

    const ruler = doc.getElementById("tcv-mm-ruler");
    const pxPerMm = ruler ? ruler.getBoundingClientRect().height / 100 : 96 / 25.4;
    const footerReserveMm = Math.max(
      preview.footer_spacing_mm ?? 6,
      preview.show_page_numbers ? 6 : 0
    );
    const printableHeightMm = Math.max(
      40,
      preview.height_mm -
        preview.margins.top_mm -
        preview.margins.bottom_mm -
        footerReserveMm
    );
    const maxHeightPx = printableHeightMm * pxPerMm;

    const headerEl = doc.getElementById("tcv-measure-header");
    const headerHeight = measureOuterHeight(headerEl);
    const unitEls = Array.from(
      doc.querySelectorAll<HTMLElement>(".tcv-measure-unit")
    );

    const nextPages: PaginatedPage[] = [];
    let activePage: PaginatedPage = { includeHeader: true, fragments: [] };
    let usedHeight = headerHeight;
    let oversizedBlocks = 0;

    for (let i = 0; i < preview.units.length; i += 1) {
      const unit = preview.units[i];
      const unitEl = unitEls[i] ?? null;
      const firstChild = unitEl?.firstElementChild as HTMLElement | null;
      const unitHeight = Math.max(
        measureOuterHeight(unitEl),
        measureOuterHeight(firstChild)
      );
      if (unitHeight > maxHeightPx) {
        oversizedBlocks += 1;
      }

      if (unit.break_before && activePage.fragments.length > 0) {
        nextPages.push(activePage);
        activePage = { includeHeader: false, fragments: [] };
        usedHeight = 0;
      }

      let requiredHeight = unitHeight;
      if (
        !preview.allow_orphan_headings &&
        unit.keep_with_next &&
        i + 1 < preview.units.length
      ) {
        const nextEl = unitEls[i + 1] ?? null;
        const nextChild = nextEl?.firstElementChild as HTMLElement | null;
        const nextHeight = Math.max(
          measureOuterHeight(nextEl),
          measureOuterHeight(nextChild)
        );
        requiredHeight += nextHeight;
      }

      if (
        activePage.fragments.length > 0 &&
        usedHeight + requiredHeight > maxHeightPx
      ) {
        nextPages.push(activePage);
        activePage = { includeHeader: false, fragments: [] };
        usedHeight = 0;
      }

      activePage.fragments.push(unit.html);
      usedHeight += unitHeight;

      if (unit.break_after && i < preview.units.length - 1) {
        nextPages.push(activePage);
        activePage = { includeHeader: false, fragments: [] };
        usedHeight = 0;
      }
    }

    nextPages.push(activePage);
    setPages(nextPages);
    setOverflowNotice(
      oversizedBlocks > 0
        ? `${oversizedBlocks} entry exceeds single-page printable height; consider splitting bullets.`
        : null
    );
    setCurrentPage((prev) => Math.min(prev, Math.max(0, nextPages.length - 1)));
  };

  useEffect(() => {
    if (!preview) {
      setPages([]);
      return;
    }
    // Immediate fallback until measurement iframe finishes onload
    setPages((prev) =>
      prev.length > 0
        ? prev
        : [{ includeHeader: true, fragments: preview.units.map((u) => u.html) }]
    );
  }, [preview]);

  useEffect(() => {
    if (!interactive) return;

    const handleMessage = (event: MessageEvent) => {
      const payload = event.data as
        | {
            source?: string;
            type?: string;
            sectionId?: string;
            elementId?: string;
            field?: string;
            bulletIndex?: number;
            value?: string;
          }
        | undefined;
      if (!payload || payload.source !== "tailorcv-preview") return;

      if (payload.type === "select-element" && payload.sectionId && payload.elementId) {
        onSelectElement?.(payload.sectionId, payload.elementId);
      } else if (payload.type === "select-section" && payload.sectionId) {
        onSelectSection?.(payload.sectionId);
      } else if (
        payload.type === "commit-text" &&
        payload.sectionId &&
        payload.elementId &&
        payload.field !== undefined &&
        payload.value !== undefined
      ) {
        onInlineEditElement?.(
          payload.sectionId,
          payload.elementId,
          payload.field,
          payload.value,
          payload.bulletIndex
        );
      } else if (
        payload.type === "commit-section-title" &&
        payload.sectionId &&
        payload.value !== undefined
      ) {
        onInlineEditSectionTitle?.(payload.sectionId, payload.value);
      }
    };

    window.addEventListener("message", handleMessage);
    return () => window.removeEventListener("message", handleMessage);
  }, [
    interactive,
    onSelectElement,
    onSelectSection,
    onInlineEditElement,
    onInlineEditSectionTitle,
  ]);

  const syncIframeSelection = (iframeDoc: Document | null | undefined) => {
    if (!iframeDoc || !interactive) return;
    iframeDoc
      .querySelectorAll("[data-tcv-selected]")
      .forEach((node) => node.removeAttribute("data-tcv-selected"));
    if (selectedElementId) {
      iframeDoc
        .querySelectorAll(`[data-tcv-element-id="${selectedElementId}"]`)
        .forEach((node) => node.setAttribute("data-tcv-selected", "true"));
    } else if (selectedSectionId) {
      iframeDoc
        .querySelectorAll(`[data-tcv-section-id="${selectedSectionId}"]`)
        .forEach((node) => node.setAttribute("data-tcv-selected", "true"));
    }
  };

  useEffect(() => {
    if (!interactive) return;
    pageIframeRefs.current.forEach((iframe) => {
      syncIframeSelection(iframe.contentDocument);
    });
  });

  const totalPages = Math.max(1, pages.length);

  const visiblePages = useMemo(() => {
    if (pages.length === 0) return [];
    if (viewMode === "single") {
      const idx = Math.min(currentPage, pages.length - 1);
      return [{ page: pages[idx], pageNumber: idx + 1 }];
    }
    return pages.map((page, idx) => ({ page, pageNumber: idx + 1 }));
  }, [pages, viewMode, currentPage]);

  const buildPageSrcDoc = (page: PaginatedPage, pageNumber: number) => {
    if (!preview) return "";
    const isDe = preview.language.toLowerCase().startsWith("de");
    const pageLabel = isDe
      ? `Seite ${pageNumber} / ${totalPages}`
      : `Page ${pageNumber} / ${totalPages}`;
    const footerHtml = preview.show_page_numbers
      ? `<div style="position:absolute;bottom:${Math.max(4, preview.margins.bottom_mm * 0.45)}mm;right:${preview.margins.right_mm}mm;font-size:8pt;color:#64748b;">${pageLabel}</div>`
      : "";

    const interactiveCss = interactive
      ? `
    [data-tcv-element-id], [data-tcv-section-id] {
      cursor: pointer;
      transition: outline-color 0.12s ease;
    }
    [data-tcv-element-id]:hover {
      outline: 1px dashed #94a3b8;
      outline-offset: 2px;
    }
    [data-tcv-selected="true"] {
      outline: 1.5px solid #2563eb !important;
      outline-offset: 2px;
      border-radius: 2px;
    }
    [contenteditable="true"] {
      outline: 1.5px solid #0f172a !important;
      background: #f8fafc;
      border-radius: 2px;
      cursor: text;
    }
      `
      : "";

    const interactiveScript = interactive
      ? `
  <script>
    (function() {
      function startInlineEdit(target, commitType, meta) {
        if (!target || target.getAttribute("contenteditable") === "true") return;
        var original = target.textContent || "";
        target.setAttribute("contenteditable", "true");
        target.focus();
        function cleanup() {
          target.removeAttribute("contenteditable");
          target.removeEventListener("blur", onBlur);
          target.removeEventListener("keydown", onKeyDown);
        }
        function commit() {
          var nextVal = (target.textContent || "").trim();
          cleanup();
          if (nextVal !== original.trim()) {
            window.parent.postMessage(Object.assign({
              source: "tailorcv-preview",
              type: commitType,
              value: nextVal
            }, meta), "*");
          }
        }
        function onBlur() { commit(); }
        function onKeyDown(ev) {
          if (ev.key === "Escape") {
            target.textContent = original;
            cleanup();
          } else if (ev.key === "Enter" && !ev.shiftKey) {
            ev.preventDefault();
            target.blur();
          }
        }
        target.addEventListener("blur", onBlur);
        target.addEventListener("keydown", onKeyDown);
      }

      document.addEventListener("click", function(ev) {
        var t = ev.target;
        if (!(t instanceof HTMLElement)) return;
        if (t.getAttribute("contenteditable") === "true") return;

        var elemWrap = t.closest("[data-tcv-element-id]");
        var secWrap = t.closest("[data-tcv-section-id]");
        var editTarget = t.closest("[data-tcv-edit-field], [data-tcv-bullet-index], [data-tcv-edit-section]");

        if (elemWrap) {
          var alreadySelected = elemWrap.getAttribute("data-tcv-selected") === "true";
          var elementId = elemWrap.getAttribute("data-tcv-element-id");
          var sectionId = elemWrap.getAttribute("data-tcv-section-id");
          window.parent.postMessage({
            source: "tailorcv-preview",
            type: "select-element",
            sectionId: sectionId,
            elementId: elementId
          }, "*");

          if (alreadySelected && editTarget) {
            if (editTarget.hasAttribute("data-tcv-bullet-index")) {
              startInlineEdit(editTarget, "commit-text", {
                sectionId: sectionId,
                elementId: elementId,
                field: "bullet",
                bulletIndex: Number(editTarget.getAttribute("data-tcv-bullet-index"))
              });
            } else if (editTarget.hasAttribute("data-tcv-edit-field")) {
              startInlineEdit(editTarget, "commit-text", {
                sectionId: sectionId,
                elementId: elementId,
                field: editTarget.getAttribute("data-tcv-edit-field")
              });
            }
          }
        } else if (secWrap) {
          var secId = secWrap.getAttribute("data-tcv-section-id");
          window.parent.postMessage({
            source: "tailorcv-preview",
            type: "select-section",
            sectionId: secId
          }, "*");
          if (editTarget && editTarget.hasAttribute("data-tcv-edit-section")) {
            startInlineEdit(editTarget, "commit-section-title", { sectionId: secId });
          }
        }
      });

      document.addEventListener("dblclick", function(ev) {
        var t = ev.target;
        if (!(t instanceof HTMLElement)) return;
        var editTarget = t.closest("[data-tcv-edit-field], [data-tcv-bullet-index], [data-tcv-edit-section]");
        if (!editTarget) return;
        if (editTarget.hasAttribute("data-tcv-edit-section")) {
          startInlineEdit(editTarget, "commit-section-title", {
            sectionId: editTarget.getAttribute("data-tcv-edit-section")
          });
          return;
        }
        var elemWrap = editTarget.closest("[data-tcv-element-id]");
        if (!elemWrap) return;
        var elementId = elemWrap.getAttribute("data-tcv-element-id");
        var sectionId = elemWrap.getAttribute("data-tcv-section-id");
        if (editTarget.hasAttribute("data-tcv-bullet-index")) {
          startInlineEdit(editTarget, "commit-text", {
            sectionId: sectionId,
            elementId: elementId,
            field: "bullet",
            bulletIndex: Number(editTarget.getAttribute("data-tcv-bullet-index"))
          });
        } else {
          startInlineEdit(editTarget, "commit-text", {
            sectionId: sectionId,
            elementId: elementId,
            field: editTarget.getAttribute("data-tcv-edit-field")
          });
        }
      });
    })();
  </script>`
      : "";

    return `<!doctype html>
<html lang="${preview.language}">
<head>
  <meta charset="UTF-8" />
  <style>
    ${preview.css}
    html, body {
      margin: 0;
      padding: 0;
      width: ${preview.width_mm}mm;
      height: ${preview.height_mm}mm;
      background: #ffffff;
      overflow: hidden;
    }
    .tcv-sheet {
      position: relative;
      width: ${preview.width_mm}mm;
      height: ${preview.height_mm}mm;
      padding: ${preview.margins.top_mm}mm ${preview.margins.right_mm}mm ${preview.margins.bottom_mm}mm ${preview.margins.left_mm}mm;
      background: #ffffff;
      overflow: hidden;
    }
    ${interactiveCss}
  </style>
</head>
<body class="tcv-doc tcv-template-${preview.template_id}">
  <div class="tcv-sheet">
    <div class="tcv-content-wrap">
      ${page.includeHeader ? preview.header_html : ""}
      ${page.fragments.join("\n")}
    </div>
    ${footerHtml}
  </div>
  ${interactiveScript}
</body>
</html>`;
  };

  return (
    <div className="flex h-full flex-col overflow-hidden rounded-xl border border-slate-200 bg-slate-100">
      {/* Preview Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-4 py-2.5">
        <div className="flex items-center gap-2 text-xs text-slate-600">
          <FileText className="h-3.5 w-3.5 text-slate-400" />
          {preview ? (
            <>
              <span className="font-medium text-slate-900">
                {Math.round(preview.width_mm)} × {Math.round(preview.height_mm)} mm
              </span>
              <span className="rounded border border-slate-200 bg-slate-50 px-1.5 py-0.5 text-[11px] capitalize text-slate-600">
                {preview.template_id}
              </span>
            </>
          ) : (
            <span>A4 Live Preview</span>
          )}
        </div>

        {/* Page Navigation */}
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            disabled={currentPage <= 0}
            onClick={() => {
              setViewMode("single");
              setCurrentPage((p) => Math.max(0, p - 1));
            }}
            aria-label="Previous page"
            className="rounded-md border border-slate-200 p-1 text-slate-600 hover:bg-slate-50 disabled:opacity-35"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
          </button>
          <span className="min-w-[82px] text-center text-xs font-medium text-slate-700">
            Page {Math.min(currentPage + 1, totalPages)} of {totalPages}
          </span>
          <button
            type="button"
            disabled={currentPage >= totalPages - 1}
            onClick={() => {
              setViewMode("single");
              setCurrentPage((p) => Math.min(totalPages - 1, p + 1));
            }}
            aria-label="Next page"
            className="rounded-md border border-slate-200 p-1 text-slate-600 hover:bg-slate-50 disabled:opacity-35"
          >
            <ChevronRight className="h-3.5 w-3.5" />
          </button>

          <button
            type="button"
            onClick={() =>
              setViewMode((m) => (m === "all" ? "single" : "all"))
            }
            className="ml-1 inline-flex items-center gap-1 rounded-md border border-slate-200 px-2 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-50"
          >
            <Columns2 className="h-3 w-3" />
            <span>{viewMode === "all" ? "All Pages" : "Single Page"}</span>
          </button>
        </div>

        {/* Zoom Controls */}
        <div className="flex items-center gap-1">
          <button
            type="button"
            disabled={zoom <= 0.45}
            onClick={() => setZoom((z) => Math.max(0.4, Number((z - 0.1).toFixed(2))))}
            aria-label="Zoom out"
            className="rounded-md border border-slate-200 p-1 text-slate-600 hover:bg-slate-50 disabled:opacity-35"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <select
            aria-label="Zoom level"
            value={String(zoom)}
            onChange={(e) => setZoom(Number(e.target.value))}
            className="rounded-md border border-slate-200 bg-white px-2 py-1 text-xs font-medium text-slate-700"
          >
            <option value="0.5">50%</option>
            <option value="0.65">65%</option>
            <option value="0.75">75%</option>
            <option value="0.9">90%</option>
            <option value="1">100%</option>
            <option value="1.2">120%</option>
          </select>
          <button
            type="button"
            disabled={zoom >= 1.3}
            onClick={() => setZoom((z) => Math.min(1.3, Number((z + 0.1).toFixed(2))))}
            aria-label="Zoom in"
            className="rounded-md border border-slate-200 p-1 text-slate-600 hover:bg-slate-50 disabled:opacity-35"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Hidden Measurement Frame */}
      {preview ? (
        <iframe
          ref={measureIframeRef}
          title="A4 Pagination Measurer"
          srcDoc={measureSrcDoc}
          onLoad={computePagination}
          className="pointer-events-none fixed -left-[9999px] top-0 h-[1200px] w-[900px] opacity-0"
        />
      ) : null}

      {/* Preview Viewport */}
      <div className="relative flex-1 overflow-auto p-6">
        {error ? (
          <div className="mx-auto max-w-md rounded-xl border border-rose-200 bg-rose-50 p-4 text-xs text-rose-700">
            {error}
          </div>
        ) : !preview ? (
          <div className="flex h-full items-center justify-center text-xs text-slate-500">
            Select or create a resume to inspect the live A4 preview.
          </div>
        ) : (
          <div className="flex flex-col items-center gap-6">
            {overflowNotice ? (
              <div className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-1.5 text-[11px] font-medium text-amber-800">
                {overflowNotice}
              </div>
            ) : null}
            {isLoading ? (
              <span className="rounded-full border border-slate-200 bg-white px-3 py-1 text-[11px] font-medium text-slate-500 shadow-xs">
                Updating preview...
              </span>
            ) : null}

            {visiblePages.map(({ page, pageNumber }) => (
              <div key={pageNumber} className="flex flex-col items-center gap-1.5">
                <div
                  style={{
                    width: `calc(${preview.width_mm}mm * ${zoom})`,
                    height: `calc(${preview.height_mm}mm * ${zoom})`,
                  }}
                  className="relative overflow-hidden rounded-xs border border-slate-300 bg-white shadow-md"
                >
                  <iframe
                    ref={(el) => {
                      if (el) {
                        pageIframeRefs.current.set(pageNumber, el);
                      } else {
                        pageIframeRefs.current.delete(pageNumber);
                      }
                    }}
                    onLoad={(ev) => {
                      syncIframeSelection(ev.currentTarget.contentDocument);
                    }}
                    title={`Resume A4 Page ${pageNumber}`}
                    srcDoc={buildPageSrcDoc(page, pageNumber)}
                    scrolling="no"
                    style={{
                      width: `${preview.width_mm}mm`,
                      height: `${preview.height_mm}mm`,
                      transform: `scale(${zoom})`,
                      transformOrigin: "top left",
                    }}
                    className="block border-0"
                  />
                </div>
                <span className="text-[11px] font-medium text-slate-500">
                  Page {pageNumber} of {totalPages}
                </span>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
