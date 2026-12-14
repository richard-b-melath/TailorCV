import { RotateCcw, Save } from "lucide-react";
import { useState } from "react";
import type {
  DocumentLayoutConfig,
  GlobalLayoutSettings,
  PageConfiguration,
  SemanticElementKey,
  SemanticElementLayout,
} from "../../api/types";
import {
  emptyDocumentLayoutConfig,
  emptySemanticLayout,
} from "../../utils/templatePreviewDoc";

interface LayoutControlsPanelProps {
  pageConfig: PageConfiguration;
  layoutConfig: DocumentLayoutConfig;
  onChangePageConfig: (next: PageConfiguration, coalesceKey?: string) => void;
  onChangeLayoutConfig: (next: DocumentLayoutConfig, coalesceKey?: string) => void;
  onSaveCustomLayout?: () => void;
  saveLayoutLabel?: string;
}

const FONT_FAMILIES = [
  { label: "Template Default", value: "" },
  {
    label: "Inter / Sans-Serif",
    value: "Inter, 'Segoe UI', Roboto, Arial, sans-serif",
  },
  {
    label: "Helvetica / Arial",
    value: "Inter, 'Helvetica Neue', Arial, sans-serif",
  },
  {
    label: "Georgia / Serif",
    value: "Georgia, 'Times New Roman', serif",
  },
];

const SEMANTIC_ELEMENT_LABELS: Array<{
  key: SemanticElementKey;
  label: string;
  hasDimensions?: boolean;
}> = [
  { key: "full_name", label: "Full Name" },
  { key: "contact_info", label: "Contact Information" },
  { key: "profile_summary", label: "Profile Summary" },
  { key: "section_headings", label: "Section Headings" },
  { key: "job_titles", label: "Job Titles" },
  { key: "company_names", label: "Company Names" },
  { key: "employment_dates", label: "Employment Dates", hasDimensions: true },
  { key: "bullet_points", label: "Bullet Points" },
  { key: "education_entries", label: "Education Entries" },
  { key: "skills", label: "Skills" },
  { key: "projects", label: "Projects" },
  { key: "languages", label: "Languages" },
  { key: "photograph", label: "Photograph", hasDimensions: true },
  { key: "signature", label: "Signature", hasDimensions: true },
];

function SliderNumberControl({
  label,
  unit,
  value,
  fallbackPlaceholder,
  min,
  max,
  step,
  onChange,
  onReset,
}: {
  label: string;
  unit: string;
  value: number | null;
  fallbackPlaceholder: string;
  min: number;
  max: number;
  step: number;
  onChange: (next: number) => void;
  onReset?: () => void;
}) {
  const sliderVal = value ?? min;
  return (
    <div className="space-y-1">
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-medium text-slate-700">
          {label} ({unit})
        </span>
        <div className="flex items-center gap-1">
          <input
            type="number"
            min={min}
            max={max}
            step={step}
            placeholder={fallbackPlaceholder}
            value={value ?? ""}
            onChange={(e) => {
              if (!e.target.value && onReset) {
                onReset();
                return;
              }
              const parsed = Number(e.target.value);
              if (!Number.isNaN(parsed)) {
                onChange(Math.max(min, Math.min(max, parsed)));
              }
            }}
            className="w-16 rounded border border-slate-200 bg-white px-1.5 py-0.5 text-right text-xs"
          />
          {onReset && value !== null ? (
            <button
              type="button"
              onClick={onReset}
              title={`Reset ${label}`}
              aria-label={`Reset ${label}`}
              className="rounded p-0.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              <RotateCcw className="h-3 w-3" />
            </button>
          ) : null}
        </div>
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={sliderVal}
        onChange={(e) => onChange(Number(e.target.value))}
        className="h-1.5 w-full cursor-pointer accent-slate-900"
      />
    </div>
  );
}

export function LayoutControlsPanel({
  pageConfig,
  layoutConfig,
  onChangePageConfig,
  onChangeLayoutConfig,
  onSaveCustomLayout,
  saveLayoutLabel = "Save Custom Layout",
}: LayoutControlsPanelProps) {
  const [selectedSemantic, setSelectedSemantic] =
    useState<SemanticElementKey>("section_headings");

  const g = layoutConfig.global_settings;
  const activeRule = layoutConfig.elements[selectedSemantic];
  const activeMeta =
    SEMANTIC_ELEMENT_LABELS.find((s) => s.key === selectedSemantic) ??
    SEMANTIC_ELEMENT_LABELS[0];

  const updateGlobal = <K extends keyof GlobalLayoutSettings>(
    key: K,
    val: GlobalLayoutSettings[K],
    cKey?: string
  ) => {
    onChangeLayoutConfig(
      {
        ...layoutConfig,
        global_settings: { ...g, [key]: val },
      },
      cKey
    );
  };

  const updateSemantic = (
    patch: Partial<SemanticElementLayout>,
    cKey?: string
  ) => {
    onChangeLayoutConfig(
      {
        ...layoutConfig,
        elements: {
          ...layoutConfig.elements,
          [selectedSemantic]: { ...activeRule, ...patch },
        },
      },
      cKey
    );
  };

  return (
    <div className="space-y-5 text-xs">
      {/* Global Page Size & Margins */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h4 className="text-xs font-semibold text-slate-900">
            Page Size & Margins (mm)
          </h4>
          <button
            type="button"
            onClick={() =>
              onChangePageConfig({
                ...pageConfig,
                dimensions: {
                  format: "A4",
                  width_mm: 210,
                  height_mm: 297,
                  orientation: "portrait",
                },
                margins: {
                  top_mm: 18,
                  right_mm: 18,
                  bottom_mm: 18,
                  left_mm: 20,
                },
              })
            }
            className="inline-flex items-center gap-1 text-[11px] text-slate-500 hover:text-slate-800"
          >
            <RotateCcw className="h-3 w-3" />
            <span>Reset Page</span>
          </button>
        </div>

        <div className="grid grid-cols-2 gap-2">
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">Page Size</span>
            <select
              value={pageConfig.dimensions.format}
              onChange={(e) => {
                const fmt = e.target.value as "A4" | "Letter" | "Custom";
                const orient = pageConfig.dimensions.orientation;
                let w = pageConfig.dimensions.width_mm;
                let h = pageConfig.dimensions.height_mm;
                if (fmt === "A4") {
                  w = orient === "landscape" ? 297 : 210;
                  h = orient === "landscape" ? 210 : 297;
                } else if (fmt === "Letter") {
                  w = orient === "landscape" ? 279.4 : 215.9;
                  h = orient === "landscape" ? 215.9 : 279.4;
                }
                onChangePageConfig({
                  ...pageConfig,
                  dimensions: { ...pageConfig.dimensions, format: fmt, width_mm: w, height_mm: h },
                });
              }}
              className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs"
            >
              <option value="A4">A4 (210 × 297 mm)</option>
              <option value="Letter">Letter (215.9 × 279.4 mm)</option>
              <option value="Custom">Custom (mm)</option>
            </select>
          </label>

          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">Orientation</span>
            <select
              value={pageConfig.dimensions.orientation}
              onChange={(e) => {
                const orient = e.target.value as "portrait" | "landscape";
                const curW = pageConfig.dimensions.width_mm;
                const curH = pageConfig.dimensions.height_mm;
                const shouldSwap =
                  (orient === "landscape" && curW < curH) ||
                  (orient === "portrait" && curW > curH);
                onChangePageConfig({
                  ...pageConfig,
                  dimensions: {
                    ...pageConfig.dimensions,
                    orientation: orient,
                    width_mm: shouldSwap ? curH : curW,
                    height_mm: shouldSwap ? curW : curH,
                  },
                });
              }}
              className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs"
            >
              <option value="portrait">Portrait</option>
              <option value="landscape">Landscape</option>
            </select>
          </label>
        </div>

        <div className="grid grid-cols-2 gap-3">
          {(
            [
              ["top_mm", "Top Margin", 18],
              ["bottom_mm", "Bottom Margin", 18],
              ["left_mm", "Left Margin", 20],
              ["right_mm", "Right Margin", 18],
            ] as const
          ).map(([key, label, defVal]) => (
            <SliderNumberControl
              key={key}
              label={label}
              unit="mm"
              value={pageConfig.margins[key]}
              fallbackPlaceholder={String(defVal)}
              min={5}
              max={45}
              step={1}
              onChange={(v) =>
                onChangePageConfig(
                  {
                    ...pageConfig,
                    margins: { ...pageConfig.margins, [key]: v },
                  },
                  `margin-${key}`
                )
              }
              onReset={() =>
                onChangePageConfig({
                  ...pageConfig,
                  margins: { ...pageConfig.margins, [key]: defVal },
                })
              }
            />
          ))}
        </div>
      </section>

      {/* Global Typography & Spacing */}
      <section className="space-y-3 border-t border-slate-100 pt-4">
        <h4 className="text-xs font-semibold text-slate-900">
          Global Typography & Layout Spacing
        </h4>

        <label className="block space-y-1">
          <span className="text-[11px] text-slate-600">Global Font</span>
          <select
            value={g.font_family ?? ""}
            onChange={(e) => updateGlobal("font_family", e.target.value || null)}
            className="w-full rounded border border-slate-200 bg-white px-2 py-1.5 text-xs"
          >
            {FONT_FAMILIES.map((f) => (
              <option key={f.label} value={f.value}>
                {f.label}
              </option>
            ))}
          </select>
        </label>

        <div className="grid grid-cols-2 gap-3">
          <SliderNumberControl
            label="Font Size"
            unit="pt"
            value={g.font_size_pt}
            fallbackPlaceholder="Auto"
            min={8}
            max={14}
            step={0.5}
            onChange={(v) => updateGlobal("font_size_pt", v, "g-fsize")}
            onReset={() => updateGlobal("font_size_pt", null)}
          />
          <SliderNumberControl
            label="Line Height"
            unit="x"
            value={g.line_height}
            fallbackPlaceholder="Auto"
            min={1.1}
            max={2.1}
            step={0.05}
            onChange={(v) => updateGlobal("line_height", v, "g-lh")}
            onReset={() => updateGlobal("line_height", null)}
          />
          <SliderNumberControl
            label="Header Spacing"
            unit="mm"
            value={g.header_spacing_mm}
            fallbackPlaceholder="Auto"
            min={0}
            max={25}
            step={0.5}
            onChange={(v) => updateGlobal("header_spacing_mm", v, "g-hdr")}
            onReset={() => updateGlobal("header_spacing_mm", null)}
          />
          <SliderNumberControl
            label="Footer Spacing"
            unit="mm"
            value={g.footer_spacing_mm}
            fallbackPlaceholder="Auto"
            min={0}
            max={25}
            step={0.5}
            onChange={(v) => updateGlobal("footer_spacing_mm", v, "g-ftr")}
            onReset={() => updateGlobal("footer_spacing_mm", null)}
          />
          <SliderNumberControl
            label="Section Spacing"
            unit="mm"
            value={g.section_spacing_mm}
            fallbackPlaceholder="Auto"
            min={1}
            max={18}
            step={0.5}
            onChange={(v) => updateGlobal("section_spacing_mm", v, "g-sec")}
            onReset={() => updateGlobal("section_spacing_mm", null)}
          />
          <SliderNumberControl
            label="Paragraph Spacing"
            unit="mm"
            value={g.paragraph_spacing_mm}
            fallbackPlaceholder="Auto"
            min={0.5}
            max={14}
            step={0.5}
            onChange={(v) => updateGlobal("paragraph_spacing_mm", v, "g-para")}
            onReset={() => updateGlobal("paragraph_spacing_mm", null)}
          />
          <SliderNumberControl
            label="Column Gap"
            unit="mm"
            value={g.column_gap_mm}
            fallbackPlaceholder="Auto"
            min={1}
            max={20}
            step={0.5}
            onChange={(v) => updateGlobal("column_gap_mm", v, "g-col")}
            onReset={() => updateGlobal("column_gap_mm", null)}
          />
          <SliderNumberControl
            label="Content Width"
            unit="mm"
            value={g.content_width_mm}
            fallbackPlaceholder="Full"
            min={100}
            max={200}
            step={2}
            onChange={(v) => updateGlobal("content_width_mm", v, "g-cw")}
            onReset={() => updateGlobal("content_width_mm", null)}
          />
        </div>
      </section>

      {/* Independent Spacing Controls (14 Core Semantic Elements) */}
      <section className="space-y-3 border-t border-slate-100 pt-4">
        <div className="flex items-center justify-between gap-2">
          <h4 className="text-xs font-semibold text-slate-900">
            Independent Element Spacing
          </h4>
          <button
            type="button"
            onClick={() =>
              onChangeLayoutConfig({
                ...layoutConfig,
                elements: {
                  ...layoutConfig.elements,
                  [selectedSemantic]: emptySemanticLayout(),
                },
              })
            }
            className="inline-flex items-center gap-1 text-[11px] text-slate-500 hover:text-slate-800"
          >
            <RotateCcw className="h-3 w-3" />
            <span>Reset Element</span>
          </button>
        </div>

        <label className="block space-y-1">
          <span className="text-[11px] text-slate-600">Target Element</span>
          <select
            aria-label="Target semantic element"
            value={selectedSemantic}
            onChange={(e) =>
              setSelectedSemantic(e.target.value as SemanticElementKey)
            }
            className="w-full rounded border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-800"
          >
            {SEMANTIC_ELEMENT_LABELS.map((item) => (
              <option key={item.key} value={item.key}>
                {item.label}
              </option>
            ))}
          </select>
        </label>

        <div className="grid grid-cols-2 gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
          <SliderNumberControl
            label="Before"
            unit="mm"
            value={activeRule.before_mm}
            fallbackPlaceholder="Auto"
            min={0}
            max={25}
            step={0.5}
            onChange={(v) => updateSemantic({ before_mm: v }, `sem-${selectedSemantic}-b`)}
            onReset={() => updateSemantic({ before_mm: null })}
          />
          <SliderNumberControl
            label="After"
            unit="mm"
            value={activeRule.after_mm}
            fallbackPlaceholder="Auto"
            min={0}
            max={25}
            step={0.5}
            onChange={(v) => updateSemantic({ after_mm: v }, `sem-${selectedSemantic}-a`)}
            onReset={() => updateSemantic({ after_mm: null })}
          />
          <SliderNumberControl
            label="Font Size"
            unit="pt"
            value={activeRule.font_size_pt}
            fallbackPlaceholder="Auto"
            min={6}
            max={32}
            step={0.5}
            onChange={(v) => updateSemantic({ font_size_pt: v }, `sem-${selectedSemantic}-fs`)}
            onReset={() => updateSemantic({ font_size_pt: null })}
          />
          <SliderNumberControl
            label="Line Height"
            unit="x"
            value={activeRule.line_height}
            fallbackPlaceholder="Auto"
            min={0.9}
            max={2.4}
            step={0.05}
            onChange={(v) => updateSemantic({ line_height: v }, `sem-${selectedSemantic}-lh`)}
            onReset={() => updateSemantic({ line_height: null })}
          />
          {activeMeta.hasDimensions ? (
            <>
              <SliderNumberControl
                label="Width"
                unit="mm"
                value={activeRule.width_mm}
                fallbackPlaceholder="Auto"
                min={10}
                max={120}
                step={1}
                onChange={(v) => updateSemantic({ width_mm: v }, `sem-${selectedSemantic}-w`)}
                onReset={() => updateSemantic({ width_mm: null })}
              />
              <SliderNumberControl
                label="Height"
                unit="mm"
                value={activeRule.height_mm}
                fallbackPlaceholder="Auto"
                min={8}
                max={100}
                step={1}
                onChange={(v) => updateSemantic({ height_mm: v }, `sem-${selectedSemantic}-h`)}
                onReset={() => updateSemantic({ height_mm: null })}
              />
            </>
          ) : null}
        </div>
      </section>

      {/* Pagination Behavior + Reset All / Save */}
      <section className="space-y-3 border-t border-slate-100 pt-4">
        <label className="flex items-center gap-2 text-slate-700">
          <input
            type="checkbox"
            checked={pageConfig.page_breaks.avoid_split_blocks}
            onChange={(e) =>
              onChangePageConfig({
                ...pageConfig,
                page_breaks: {
                  ...pageConfig.page_breaks,
                  avoid_split_blocks: e.target.checked,
                },
              })
            }
          />
          <span>Prevent splitting entries across pages</span>
        </label>
        <label className="flex items-center gap-2 text-slate-700">
          <input
            type="checkbox"
            checked={!pageConfig.page_breaks.allow_orphan_headings}
            onChange={(e) =>
              onChangePageConfig({
                ...pageConfig,
                page_breaks: {
                  ...pageConfig.page_breaks,
                  allow_orphan_headings: !e.target.checked,
                },
              })
            }
          />
          <span>Keep section headings with next entry</span>
        </label>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-2">
          <button
            type="button"
            onClick={() => onChangeLayoutConfig(emptyDocumentLayoutConfig())}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Reset All Layout</span>
          </button>

          {onSaveCustomLayout ? (
            <button
              type="button"
              onClick={onSaveCustomLayout}
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-slate-800"
            >
              <Save className="h-3.5 w-3.5" />
              <span>{saveLayoutLabel}</span>
            </button>
          ) : null}
        </div>
      </section>
    </div>
  );
}
