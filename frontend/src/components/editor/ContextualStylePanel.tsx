import {
  AlignCenter,
  AlignJustify,
  AlignLeft,
  AlignRight,
  ArrowDown,
  ArrowUp,
  Copy,
  Eye,
  EyeOff,
  RotateCcw,
  Trash2,
} from "lucide-react";
import type { ElementStyle, ResumeElement, TextAlignment } from "../../api/types";
import { defaultElementStyle } from "../../utils/templatePreviewDoc";

interface ContextualStylePanelProps {
  element: ResumeElement;
  canMoveUp: boolean;
  canMoveDown: boolean;
  onMove: (delta: -1 | 1) => void;
  onDuplicate: () => void;
  onDelete: () => void;
  onToggleVisible: () => void;
  onUpdateStyle: (nextStyle: ElementStyle, coalesceKey?: string) => void;
}

const ALIGNMENTS: Array<{ value: TextAlignment; icon: typeof AlignLeft; label: string }> = [
  { value: "left", icon: AlignLeft, label: "Align Left" },
  { value: "center", icon: AlignCenter, label: "Align Center" },
  { value: "right", icon: AlignRight, label: "Align Right" },
  { value: "justify", icon: AlignJustify, label: "Justify" },
];

const FONT_OPTIONS = [
  { label: "Inherit / Inter", value: "Inter" },
  { label: "Segoe UI / Sans", value: "'Segoe UI', Arial, sans-serif" },
  { label: "Helvetica / Arial", value: "'Helvetica Neue', Arial, sans-serif" },
  { label: "Georgia / Serif", value: "Georgia, 'Times New Roman', serif" },
];

export function ContextualStylePanel({
  element,
  canMoveUp,
  canMoveDown,
  onMove,
  onDuplicate,
  onDelete,
  onToggleVisible,
  onUpdateStyle,
}: ContextualStylePanelProps) {
  const { style } = element;
  const { typography } = style;

  const updateTypo = (
    patch: Partial<ElementStyle["typography"]>,
    coalesceKey?: string
  ) => {
    onUpdateStyle(
      {
        ...style,
        typography: { ...typography, ...patch },
      },
      coalesceKey
    );
  };

  return (
    <div className="space-y-4 rounded-xl border border-blue-200 bg-blue-50/40 p-4 text-xs">
      {/* Header & Element Actions */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-blue-100 pb-3">
        <div>
          <span className="rounded bg-blue-100 px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-blue-800">
            {element.element_type.replace("_", " ")}
          </span>
          <p className="mt-1 font-mono text-[10px] text-slate-500">
            ID: {element.id.slice(0, 8)}
          </p>
        </div>

        <div className="flex items-center gap-1">
          <button
            type="button"
            disabled={!canMoveUp}
            onClick={() => onMove(-1)}
            title="Move element up"
            aria-label="Move element up"
            className="rounded border border-slate-200 bg-white p-1 text-slate-600 hover:bg-slate-50 disabled:opacity-35"
          >
            <ArrowUp className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            disabled={!canMoveDown}
            onClick={() => onMove(1)}
            title="Move element down"
            aria-label="Move element down"
            className="rounded border border-slate-200 bg-white p-1 text-slate-600 hover:bg-slate-50 disabled:opacity-35"
          >
            <ArrowDown className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={onToggleVisible}
            title={element.visible ? "Hide element" : "Show element"}
            aria-label={element.visible ? "Hide element" : "Show element"}
            className={`rounded border p-1 ${
              element.visible
                ? "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                : "border-amber-300 bg-amber-50 text-amber-800"
            }`}
          >
            {element.visible ? (
              <Eye className="h-3.5 w-3.5" />
            ) : (
              <EyeOff className="h-3.5 w-3.5" />
            )}
          </button>
          <button
            type="button"
            onClick={onDuplicate}
            title="Duplicate element"
            aria-label="Duplicate element"
            className="rounded border border-slate-200 bg-white p-1 text-slate-600 hover:bg-slate-50"
          >
            <Copy className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => onUpdateStyle(defaultElementStyle())}
            title="Reset element styling"
            aria-label="Reset element styling"
            className="rounded border border-slate-200 bg-white p-1 text-slate-600 hover:bg-slate-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={onDelete}
            title="Delete element"
            aria-label="Delete element"
            className="rounded border border-slate-200 bg-white p-1 text-slate-600 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Alignment */}
      <div className="space-y-1.5">
        <span className="block text-[11px] font-medium text-slate-700">
          Text Alignment
        </span>
        <div className="grid grid-cols-4 gap-1.5">
          {ALIGNMENTS.map((a) => {
            const Icon = a.icon;
            const active = style.alignment === a.value;
            return (
              <button
                key={a.value}
                type="button"
                aria-label={a.label}
                onClick={() => onUpdateStyle({ ...style, alignment: a.value })}
                className={`flex items-center justify-center rounded-md border py-1.5 ${
                  active
                    ? "border-slate-900 bg-slate-900 text-white"
                    : "border-slate-200 bg-white text-slate-600 hover:bg-slate-50"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
              </button>
            );
          })}
        </div>
      </div>

      {/* Typography Controls */}
      <div className="grid grid-cols-2 gap-2.5">
        <label className="col-span-2 space-y-1">
          <span className="text-[11px] text-slate-600">Font Family</span>
          <select
            value={typography.font_family}
            onChange={(e) => updateTypo({ font_family: e.target.value })}
            className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
          >
            {FONT_OPTIONS.map((f) => (
              <option key={f.value} value={f.value}>
                {f.label}
              </option>
            ))}
          </select>
        </label>

        <label className="space-y-1">
          <span className="text-[11px] text-slate-600">Font Size (pt)</span>
          <input
            type="number"
            min={6}
            max={36}
            step={0.5}
            value={typography.font_size_pt}
            onChange={(e) =>
              updateTypo(
                { font_size_pt: Math.max(6, Math.min(36, Number(e.target.value) || 10.5)) },
                `${element.id}-fsize`
              )
            }
            className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
          />
        </label>

        <label className="space-y-1">
          <span className="text-[11px] text-slate-600">Weight</span>
          <select
            value={typography.font_weight}
            onChange={(e) =>
              updateTypo({ font_weight: Number(e.target.value) })
            }
            className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
          >
            <option value={400}>Regular (400)</option>
            <option value={500}>Medium (500)</option>
            <option value={600}>Semibold (600)</option>
            <option value={700}>Bold (700)</option>
          </select>
        </label>

        <label className="space-y-1">
          <span className="text-[11px] text-slate-600">Line Height</span>
          <input
            type="number"
            min={0.9}
            max={2.6}
            step={0.05}
            value={typography.line_height}
            onChange={(e) =>
              updateTypo(
                { line_height: Math.max(0.9, Math.min(2.6, Number(e.target.value) || 1.4)) },
                `${element.id}-lh`
              )
            }
            className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
          />
        </label>

        <label className="space-y-1">
          <span className="text-[11px] text-slate-600">Letter Spacing (em)</span>
          <input
            type="number"
            min={-0.1}
            max={0.4}
            step={0.01}
            value={typography.letter_spacing_em}
            onChange={(e) =>
              updateTypo(
                { letter_spacing_em: Number(e.target.value) || 0 },
                `${element.id}-ls`
              )
            }
            className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
          />
        </label>

        <label className="space-y-1">
          <span className="text-[11px] text-slate-600">Font Style</span>
          <select
            value={typography.font_style}
            onChange={(e) =>
              updateTypo({ font_style: e.target.value as "normal" | "italic" })
            }
            className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
          >
            <option value="normal">Normal</option>
            <option value="italic">Italic</option>
          </select>
        </label>

        <label className="space-y-1">
          <span className="text-[11px] text-slate-600">Text Colour</span>
          <input
            type="color"
            value={typography.color}
            onChange={(e) => updateTypo({ color: e.target.value })}
            className="h-7 w-full cursor-pointer rounded border border-slate-200 bg-white p-0.5"
          />
        </label>
      </div>

      {/* Before/After, Margins, Padding */}
      <div className="space-y-2 border-t border-blue-100 pt-3">
        <span className="block text-[11px] font-medium text-slate-700">
          Spacing & Box Model (mm)
        </span>
        <div className="grid grid-cols-2 gap-2">
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">Before Spacing (mm)</span>
            <input
              type="number"
              min={0}
              max={40}
              step={0.5}
              placeholder="Auto"
              value={style.before_spacing_mm ?? ""}
              onChange={(e) =>
                onUpdateStyle(
                  {
                    ...style,
                    before_spacing_mm: e.target.value
                      ? Math.max(0, Number(e.target.value))
                      : null,
                  },
                  `${element.id}-bs`
                )
              }
              className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">After Spacing (mm)</span>
            <input
              type="number"
              min={0}
              max={40}
              step={0.5}
              placeholder="Auto"
              value={style.after_spacing_mm ?? ""}
              onChange={(e) =>
                onUpdateStyle(
                  {
                    ...style,
                    after_spacing_mm: e.target.value
                      ? Math.max(0, Number(e.target.value))
                      : null,
                  },
                  `${element.id}-as`
                )
              }
              className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">Margin Left / Right (mm)</span>
            <div className="grid grid-cols-2 gap-1">
              <input
                type="number"
                min={0}
                max={40}
                step={0.5}
                value={style.margin.left_mm}
                onChange={(e) =>
                  onUpdateStyle(
                    {
                      ...style,
                      margin: { ...style.margin, left_mm: Math.max(0, Number(e.target.value) || 0) },
                    },
                    `${element.id}-ml`
                  )
                }
                className="w-full rounded-md border border-slate-200 bg-white px-1.5 py-1 text-xs"
              />
              <input
                type="number"
                min={0}
                max={40}
                step={0.5}
                value={style.margin.right_mm}
                onChange={(e) =>
                  onUpdateStyle(
                    {
                      ...style,
                      margin: { ...style.margin, right_mm: Math.max(0, Number(e.target.value) || 0) },
                    },
                    `${element.id}-mr`
                  )
                }
                className="w-full rounded-md border border-slate-200 bg-white px-1.5 py-1 text-xs"
              />
            </div>
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">Padding V / H (mm)</span>
            <div className="grid grid-cols-2 gap-1">
              <input
                type="number"
                min={0}
                max={30}
                step={0.5}
                value={style.padding.top_mm}
                onChange={(e) => {
                  const v = Math.max(0, Number(e.target.value) || 0);
                  onUpdateStyle(
                    {
                      ...style,
                      padding: { ...style.padding, top_mm: v, bottom_mm: v },
                    },
                    `${element.id}-pv`
                  );
                }}
                className="w-full rounded-md border border-slate-200 bg-white px-1.5 py-1 text-xs"
              />
              <input
                type="number"
                min={0}
                max={30}
                step={0.5}
                value={style.padding.left_mm}
                onChange={(e) => {
                  const v = Math.max(0, Number(e.target.value) || 0);
                  onUpdateStyle(
                    {
                      ...style,
                      padding: { ...style.padding, left_mm: v, right_mm: v },
                    },
                    `${element.id}-ph`
                  );
                }}
                className="w-full rounded-md border border-slate-200 bg-white px-1.5 py-1 text-xs"
              />
            </div>
          </label>
        </div>
      </div>

      {/* Dimensions & Borders */}
      <div className="grid grid-cols-2 gap-2 border-t border-blue-100 pt-3">
        <label className="space-y-1">
          <span className="text-[11px] text-slate-600">Width Mode</span>
          <select
            value={style.width.mode}
            onChange={(e) => {
              const mode = e.target.value as ElementStyle["width"]["mode"];
              onUpdateStyle({
                ...style,
                width: {
                  ...style.width,
                  mode,
                  value: mode === "percent" ? 100 : mode === "mm" ? 150 : null,
                },
              });
            }}
            className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
          >
            <option value="full">Full</option>
            <option value="auto">Auto</option>
            <option value="percent">Percent (%)</option>
            <option value="mm">Fixed (mm)</option>
          </select>
        </label>

        <label className="space-y-1">
          <span className="text-[11px] text-slate-600">Height (mm, 0=Auto)</span>
          <input
            type="number"
            min={0}
            max={250}
            step={1}
            value={style.height.mode === "mm" ? (style.height.value_mm ?? 0) : 0}
            onChange={(e) => {
              const v = Number(e.target.value) || 0;
              onUpdateStyle(
                {
                  ...style,
                  height:
                    v > 0
                      ? { ...style.height, mode: "mm", value_mm: v }
                      : { ...style.height, mode: "auto", value_mm: null },
                },
                `${element.id}-ht`
              );
            }}
            className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
          />
        </label>

        <label className="space-y-1">
          <span className="text-[11px] text-slate-600">Border Style</span>
          <select
            value={style.border.style}
            onChange={(e) => {
              const bStyle = e.target.value as ElementStyle["border"]["style"];
              onUpdateStyle({
                ...style,
                border: {
                  ...style.border,
                  style: bStyle,
                  width_pt: bStyle === "none" ? 0 : Math.max(0.5, style.border.width_pt),
                },
              });
            }}
            className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
          >
            <option value="none">None</option>
            <option value="solid">Solid</option>
            <option value="dashed">Dashed</option>
          </select>
        </label>

        <label className="space-y-1">
          <span className="text-[11px] text-slate-600">Border Width (pt)</span>
          <input
            type="number"
            min={0}
            max={6}
            step={0.5}
            value={style.border.width_pt}
            onChange={(e) => {
              const w = Math.max(0, Math.min(6, Number(e.target.value) || 0));
              onUpdateStyle(
                {
                  ...style,
                  border: {
                    ...style.border,
                    width_pt: w,
                    style: w > 0 && style.border.style === "none" ? "solid" : style.border.style,
                  },
                },
                `${element.id}-bw`
              );
            }}
            className="w-full rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
          />
        </label>
      </div>
    </div>
  );
}
