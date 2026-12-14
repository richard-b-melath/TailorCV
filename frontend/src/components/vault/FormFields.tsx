import { AlertCircle, CheckCircle2, Loader2, Plus, X } from "lucide-react";
import { useState, type ReactNode } from "react";

export type SaveIndicatorState = "idle" | "dirty" | "saving" | "saved" | "error";

export function SaveStatusBadge({
  status,
  message,
}: {
  status: SaveIndicatorState;
  message?: string | null;
}) {
  if (status === "saving") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-600">
        <Loader2 className="h-3.5 w-3.5 animate-spin" />
        <span>Saving...</span>
      </span>
    );
  }
  if (status === "saved") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-md border border-emerald-200 bg-emerald-50 px-2.5 py-1 text-xs font-medium text-emerald-700">
        <CheckCircle2 className="h-3.5 w-3.5" />
        <span>{message || "Saved locally"}</span>
      </span>
    );
  }
  if (status === "dirty") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-md border border-amber-200 bg-amber-50 px-2.5 py-1 text-xs font-medium text-amber-800">
        <span className="h-1.5 w-1.5 rounded-full bg-amber-500" />
        <span>Unsaved changes</span>
      </span>
    );
  }
  if (status === "error") {
    return (
      <span className="inline-flex items-center gap-1.5 rounded-md border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-700">
        <AlertCircle className="h-3.5 w-3.5" />
        <span>{message || "Validation error"}</span>
      </span>
    );
  }
  return null;
}

export function FieldWrapper({
  label,
  required,
  error,
  hint,
  htmlFor,
  children,
}: {
  label: string;
  required?: boolean;
  error?: string;
  hint?: string;
  htmlFor?: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <label
        htmlFor={htmlFor}
        className="block text-xs font-medium text-slate-700"
      >
        {label}
        {required ? <span className="ml-0.5 text-rose-600">*</span> : null}
      </label>
      {children}
      {error ? (
        <p className="text-xs text-rose-600" role="alert">
          {error}
        </p>
      ) : hint ? (
        <p className="text-[11px] text-slate-400">{hint}</p>
      ) : null}
    </div>
  );
}

const INPUT_BASE =
  "w-full rounded-lg border bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:outline-none focus:ring-2";

function inputBorder(hasError: boolean): string {
  return hasError
    ? "border-rose-300 focus:border-rose-500 focus:ring-rose-200"
    : "border-slate-200 focus:border-slate-400 focus:ring-slate-200";
}

export function TextInput({
  id,
  label,
  value,
  onChange,
  placeholder,
  required,
  error,
  hint,
  type = "text",
  disabled,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  required?: boolean;
  error?: string;
  hint?: string;
  type?: "text" | "email" | "url" | "number";
  disabled?: boolean;
}) {
  return (
    <FieldWrapper
      label={label}
      required={required}
      error={error}
      hint={hint}
      htmlFor={id}
    >
      <input
        id={id}
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        disabled={disabled}
        className={`${INPUT_BASE} ${inputBorder(Boolean(error))} disabled:bg-slate-100 disabled:text-slate-400`}
      />
    </FieldWrapper>
  );
}

export function TextAreaInput({
  id,
  label,
  value,
  onChange,
  placeholder,
  required,
  error,
  hint,
  rows = 4,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  required?: boolean;
  error?: string;
  hint?: string;
  rows?: number;
}) {
  return (
    <FieldWrapper
      label={label}
      required={required}
      error={error}
      hint={hint}
      htmlFor={id}
    >
      <textarea
        id={id}
        rows={rows}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className={`${INPUT_BASE} ${inputBorder(Boolean(error))}`}
      />
    </FieldWrapper>
  );
}

export function SelectInput<T extends string>({
  id,
  label,
  value,
  onChange,
  options,
  required,
  error,
}: {
  id: string;
  label: string;
  value: T;
  onChange: (value: T) => void;
  options: Array<{ value: T; label: string }>;
  required?: boolean;
  error?: string;
}) {
  return (
    <FieldWrapper label={label} required={required} error={error} htmlFor={id}>
      <select
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value as T)}
        className={`${INPUT_BASE} ${inputBorder(Boolean(error))}`}
      >
        {options.map((opt) => (
          <option key={opt.value} value={opt.value}>
            {opt.label}
          </option>
        ))}
      </select>
    </FieldWrapper>
  );
}

export function TagListInput({
  id,
  label,
  items,
  onChange,
  placeholder,
  hint,
}: {
  id: string;
  label: string;
  items: string[];
  onChange: (items: string[]) => void;
  placeholder?: string;
  hint?: string;
}) {
  const [draft, setDraft] = useState("");

  const addDraft = () => {
    const parts = draft
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (parts.length === 0) return;
    const next = [...items];
    for (const part of parts) {
      if (!next.includes(part)) {
        next.push(part);
      }
    }
    onChange(next);
    setDraft("");
  };

  return (
    <FieldWrapper label={label} hint={hint} htmlFor={id}>
      <div className="flex gap-2">
        <input
          id={id}
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addDraft();
            }
          }}
          placeholder={placeholder || "Type and press Enter"}
          className={`${INPUT_BASE} border-slate-200 focus:border-slate-400 focus:ring-slate-200`}
        />
        <button
          type="button"
          onClick={addDraft}
          className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <Plus className="h-3.5 w-3.5" />
          <span>Add</span>
        </button>
      </div>
      {items.length > 0 ? (
        <div className="mt-2 flex flex-wrap gap-1.5">
          {items.map((item) => (
            <span
              key={item}
              className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-xs text-slate-700"
            >
              <span>{item}</span>
              <button
                type="button"
                aria-label={`Remove ${item}`}
                onClick={() => onChange(items.filter((i) => i !== item))}
                className="text-slate-400 hover:text-slate-700"
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          ))}
        </div>
      ) : null}
    </FieldWrapper>
  );
}

export function BulletListInput({
  id,
  label,
  items,
  onChange,
  placeholder,
  hint,
}: {
  id: string;
  label: string;
  items: string[];
  onChange: (items: string[]) => void;
  placeholder?: string;
  hint?: string;
}) {
  const [draft, setDraft] = useState("");

  const addLine = () => {
    const cleaned = draft.trim();
    if (!cleaned) return;
    if (!items.includes(cleaned)) {
      onChange([...items, cleaned]);
    }
    setDraft("");
  };

  return (
    <FieldWrapper label={label} hint={hint} htmlFor={id}>
      <div className="flex gap-2">
        <input
          id={id}
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addLine();
            }
          }}
          placeholder={placeholder || "Add bullet item and press Enter"}
          className={`${INPUT_BASE} border-slate-200 focus:border-slate-400 focus:ring-slate-200`}
        />
        <button
          type="button"
          onClick={addLine}
          className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <Plus className="h-3.5 w-3.5" />
          <span>Add</span>
        </button>
      </div>
      {items.length > 0 ? (
        <ul className="mt-2 space-y-1.5">
          {items.map((item, idx) => (
            <li
              key={`${item}-${idx}`}
              className="flex items-start justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-700"
            >
              <span className="leading-relaxed">{item}</span>
              <button
                type="button"
                aria-label={`Remove item ${idx + 1}`}
                onClick={() => onChange(items.filter((_, i) => i !== idx))}
                className="shrink-0 text-slate-400 hover:text-rose-600"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </FieldWrapper>
  );
}

// ------------------------------------------------------------------
// Shared Client-Side Validation Helpers (mirroring backend rules)
// ------------------------------------------------------------------

const EMAIL_REGEX = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;
const DATE_YM_REGEX = /^\d{4}-(0[1-9]|1[0-2])$/;
const DATE_YMD_REGEX = /^\d{4}-\d{2}-\d{2}$/;

export function isValidDateFormat(value: string): boolean {
  const trimmed = value.trim();
  if (DATE_YM_REGEX.test(trimmed)) return true;
  if (!DATE_YMD_REGEX.test(trimmed)) return false;
  const [y, m, d] = trimmed.split("-").map(Number);
  const dt = new Date(Date.UTC(y, m - 1, d));
  return (
    dt.getUTCFullYear() === y &&
    dt.getUTCMonth() === m - 1 &&
    dt.getUTCDate() === d
  );
}

export function isDateNotBefore(start: string, end: string): boolean {
  const toSortable = (v: string) => (v.trim().length === 7 ? `${v.trim()}-01` : v.trim());
  return toSortable(end) >= toSortable(start);
}

export function isValidEmail(value: string): boolean {
  return EMAIL_REGEX.test(value.trim());
}

export function isValidOptionalUrl(value: string): boolean {
  const trimmed = value.trim();
  if (!trimmed) return true;
  try {
    const parsed = new URL(trimmed);
    return parsed.protocol === "http:" || parsed.protocol === "https:";
  } catch {
    return false;
  }
}
