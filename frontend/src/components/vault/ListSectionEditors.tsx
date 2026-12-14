import {
  ArrowDown,
  ArrowUp,
  Pencil,
  Plus,
  Save,
  Trash2,
  X,
} from "lucide-react";
import { useState, type ReactNode } from "react";
import {
  createVaultEntry,
  deleteVaultEntry,
  reorderVaultEntries,
  updateVaultEntry,
  type VaultListSlug,
} from "../../api/careerVault";
import { ApiError, type FieldErrors } from "../../api/client";
import type {
  AchievementEntry,
  AchievementPayload,
  CertificationEntry,
  CertificationPayload,
  EducationEntry,
  EducationPayload,
  EmploymentEntry,
  EmploymentPayload,
  EmploymentType,
  LanguageEntry,
  LanguagePayload,
  LanguageProficiency,
  ProjectEntry,
  ProjectPayload,
  SkillProficiency,
  SoftSkillEntry,
  SoftSkillPayload,
  TechnicalSkillEntry,
  TechnicalSkillPayload,
} from "../../api/types";
import {
  BulletListInput,
  isDateNotBefore,
  isValidDateFormat,
  isValidOptionalUrl,
  SelectInput,
  TagListInput,
  TextAreaInput,
  TextInput,
  type SaveIndicatorState,
} from "./FormFields";

interface BaseEntry {
  id: string;
}

interface FormRendererProps<TItem extends BaseEntry> {
  editingItem: TItem | null;
  onCancel: () => void;
  onSubmit: (payload: unknown) => Promise<void>;
  isBusy: boolean;
  serverFieldErrors: FieldErrors;
  serverError: string | null;
}

interface ListSectionShellProps<TItem extends BaseEntry> {
  slug: VaultListSlug;
  singularLabel: string;
  emptyTitle: string;
  emptyDescription: string;
  items: TItem[];
  onItemsChange: (items: TItem[]) => void;
  onStatusChange: (status: SaveIndicatorState, message?: string | null) => void;
  renderSummary: (item: TItem) => ReactNode;
  renderForm: (props: FormRendererProps<TItem>) => ReactNode;
}

function ListSectionShell<TItem extends BaseEntry>({
  slug,
  singularLabel,
  emptyTitle,
  emptyDescription,
  items,
  onItemsChange,
  onStatusChange,
  renderSummary,
  renderForm,
}: ListSectionShellProps<TItem>) {
  const [isFormOpen, setIsFormOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<TItem | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [isBusy, setIsBusy] = useState(false);
  const [serverFieldErrors, setServerFieldErrors] = useState<FieldErrors>({});
  const [serverError, setServerError] = useState<string | null>(null);

  const openCreate = () => {
    setEditingItem(null);
    setServerFieldErrors({});
    setServerError(null);
    setIsFormOpen(true);
  };

  const openEdit = (item: TItem) => {
    setEditingItem(item);
    setServerFieldErrors({});
    setServerError(null);
    setIsFormOpen(true);
  };

  const closeForm = () => {
    setIsFormOpen(false);
    setEditingItem(null);
    setServerFieldErrors({});
    setServerError(null);
  };

  const handleFormSubmit = async (payload: unknown) => {
    setIsBusy(true);
    setServerFieldErrors({});
    setServerError(null);
    onStatusChange("saving");
    try {
      if (editingItem) {
        const updated = await updateVaultEntry<unknown, TItem>(
          slug,
          editingItem.id,
          payload
        );
        onItemsChange(
          items.map((row) => (row.id === updated.id ? updated : row))
        );
        onStatusChange("saved", `${singularLabel} updated`);
      } else {
        const created = await createVaultEntry<unknown, TItem>(slug, payload);
        onItemsChange([...items, created]);
        onStatusChange("saved", `${singularLabel} added`);
      }
      closeForm();
    } catch (err) {
      if (err instanceof ApiError) {
        setServerFieldErrors(err.fieldErrors);
        setServerError(err.message);
        onStatusChange("error", err.message);
      } else {
        setServerError(`Unable to save ${singularLabel.toLowerCase()}.`);
        onStatusChange("error", "Save failed");
      }
    } finally {
      setIsBusy(false);
    }
  };

  const handleDelete = async (id: string) => {
    setIsBusy(true);
    onStatusChange("saving");
    try {
      await deleteVaultEntry(slug, id);
      onItemsChange(items.filter((row) => row.id !== id));
      setConfirmDeleteId(null);
      if (editingItem?.id === id) {
        closeForm();
      }
      onStatusChange("saved", `${singularLabel} deleted`);
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Delete failed";
      onStatusChange("error", msg);
    } finally {
      setIsBusy(false);
    }
  };

  const handleMove = async (index: number, delta: -1 | 1) => {
    const target = index + delta;
    if (target < 0 || target >= items.length) return;
    const reordered = [...items];
    const [moved] = reordered.splice(index, 1);
    reordered.splice(target, 0, moved);
    const previous = items;
    onItemsChange(reordered);
    onStatusChange("saving");
    try {
      const savedOrder = await reorderVaultEntries<TItem>(
        slug,
        reordered.map((item) => item.id)
      );
      onItemsChange(savedOrder);
      onStatusChange("saved", "Order updated");
    } catch (err) {
      onItemsChange(previous);
      const msg = err instanceof Error ? err.message : "Reorder failed";
      onStatusChange("error", msg);
    }
  };

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-3">
        <p className="text-xs text-slate-500">
          {items.length === 0
            ? "No entries recorded yet"
            : `${items.length} ${items.length === 1 ? "entry" : "entries"} saved`}
        </p>
        {!isFormOpen ? (
          <button
            type="button"
            onClick={openCreate}
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3.5 py-2 text-xs font-medium text-white transition-colors hover:bg-slate-800"
          >
            <Plus className="h-3.5 w-3.5" />
            <span>Add {singularLabel}</span>
          </button>
        ) : null}
      </div>

      {isFormOpen ? (
        <div className="rounded-xl border border-slate-300 bg-slate-50/70 p-5">
          <div className="mb-4 flex items-center justify-between border-b border-slate-200 pb-3">
            <h4 className="text-sm font-semibold text-slate-900">
              {editingItem ? `Edit ${singularLabel}` : `New ${singularLabel}`}
            </h4>
            <button
              type="button"
              onClick={closeForm}
              className="rounded-md p-1 text-slate-400 hover:bg-slate-200/60 hover:text-slate-700"
              aria-label="Close editor"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          {renderForm({
            editingItem,
            onCancel: closeForm,
            onSubmit: handleFormSubmit,
            isBusy,
            serverFieldErrors,
            serverError,
          })}
        </div>
      ) : null}

      {items.length === 0 ? (
        <div className="rounded-xl border border-dashed border-slate-300 bg-slate-50 px-6 py-10 text-center">
          <h4 className="text-sm font-semibold text-slate-900">{emptyTitle}</h4>
          <p className="mx-auto mt-1 max-w-md text-xs text-slate-500">
            {emptyDescription}
          </p>
          {!isFormOpen ? (
            <button
              type="button"
              onClick={openCreate}
              className="mt-4 inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              <Plus className="h-3.5 w-3.5" />
              <span>Add {singularLabel}</span>
            </button>
          ) : null}
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((item, idx) => (
            <div
              key={item.id}
              className="rounded-xl border border-slate-200 bg-white p-4 transition-colors hover:border-slate-300"
            >
              <div className="flex flex-col justify-between gap-4 sm:flex-row sm:items-start">
                <div className="min-w-0 flex-1">{renderSummary(item)}</div>

                <div className="flex shrink-0 items-center gap-1">
                  <button
                    type="button"
                    disabled={idx === 0 || isBusy}
                    onClick={() => void handleMove(idx, -1)}
                    title="Move up"
                    aria-label="Move up"
                    className="rounded-md border border-slate-200 p-1.5 text-slate-500 hover:bg-slate-50 hover:text-slate-900 disabled:opacity-35"
                  >
                    <ArrowUp className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    disabled={idx === items.length - 1 || isBusy}
                    onClick={() => void handleMove(idx, 1)}
                    title="Move down"
                    aria-label="Move down"
                    className="rounded-md border border-slate-200 p-1.5 text-slate-500 hover:bg-slate-50 hover:text-slate-900 disabled:opacity-35"
                  >
                    <ArrowDown className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    disabled={isBusy}
                    onClick={() => openEdit(item)}
                    title="Edit"
                    aria-label="Edit"
                    className="rounded-md border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-50 hover:text-slate-900"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                  {confirmDeleteId === item.id ? (
                    <div className="ml-1 flex items-center gap-1">
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => void handleDelete(item.id)}
                        className="rounded-md bg-rose-600 px-2 py-1 text-[11px] font-medium text-white hover:bg-rose-700"
                      >
                        Delete
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => setConfirmDeleteId(null)}
                        className="rounded-md border border-slate-200 px-2 py-1 text-[11px] text-slate-600 hover:bg-slate-50"
                      >
                        Cancel
                      </button>
                    </div>
                  ) : (
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => setConfirmDeleteId(item.id)}
                      title="Delete"
                      aria-label="Delete"
                      className="rounded-md border border-slate-200 p-1.5 text-slate-500 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function FormFooter({
  isBusy,
  isEditing,
  onCancel,
  label,
}: {
  isBusy: boolean;
  isEditing: boolean;
  onCancel: () => void;
  label: string;
}) {
  return (
    <div className="flex items-center justify-end gap-2 border-t border-slate-200 pt-4">
      <button
        type="button"
        disabled={isBusy}
        onClick={onCancel}
        className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
      >
        Cancel
      </button>
      <button
        type="submit"
        disabled={isBusy}
        className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-60"
      >
        <Save className="h-3.5 w-3.5" />
        <span>{isEditing ? `Update ${label}` : `Save ${label}`}</span>
      </button>
    </div>
  );
}

function ChipRow({ items }: { items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div className="mt-2 flex flex-wrap gap-1.5">
      {items.map((chip) => (
        <span
          key={chip}
          className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-600"
        >
          {chip}
        </span>
      ))}
    </div>
  );
}

// ------------------------------------------------------------------
// 3. Employment History
// ------------------------------------------------------------------
const EMPLOYMENT_TYPE_OPTIONS: Array<{ value: EmploymentType; label: string }> = [
  { value: "full_time", label: "Full-time (Vollzeit)" },
  { value: "part_time", label: "Part-time (Teilzeit)" },
  { value: "contract", label: "Contract / Fixed-term" },
  { value: "freelance", label: "Freelance" },
  { value: "working_student", label: "Working Student (Werkstudent)" },
  { value: "internship", label: "Internship (Praktikum)" },
  { value: "apprenticeship", label: "Apprenticeship (Ausbildung)" },
  { value: "other", label: "Other" },
];

const EMPLOYMENT_TYPE_LABELS: Record<EmploymentType, string> = Object.fromEntries(
  EMPLOYMENT_TYPE_OPTIONS.map((o) => [o.value, o.label])
) as Record<EmploymentType, string>;

function EmploymentForm({
  editingItem,
  onCancel,
  onSubmit,
  isBusy,
  serverFieldErrors,
  serverError,
}: FormRendererProps<EmploymentEntry>) {
  const [form, setForm] = useState<EmploymentPayload>(() =>
    editingItem
      ? {
          employer: editingItem.employer,
          position: editingItem.position,
          location: editingItem.location,
          employment_type: editingItem.employment_type,
          start_date: editingItem.start_date,
          end_date: editingItem.end_date,
          is_current: editingItem.is_current,
          responsibilities: editingItem.responsibilities,
          achievements: editingItem.achievements,
          technologies: editingItem.technologies,
        }
      : {
          employer: "",
          position: "",
          location: "",
          employment_type: "full_time",
          start_date: "",
          end_date: null,
          is_current: false,
          responsibilities: [],
          achievements: [],
          technologies: [],
        }
  );
  const [errors, setErrors] = useState<FieldErrors>({});

  const mergedErrors = { ...serverFieldErrors, ...errors };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const next: FieldErrors = {};
    if (!form.employer.trim()) next.employer = "Employer is required.";
    if (!form.position.trim()) next.position = "Position is required.";
    if (!form.start_date.trim()) {
      next.start_date = "Start date is required.";
    } else if (!isValidDateFormat(form.start_date)) {
      next.start_date = "Use YYYY-MM or YYYY-MM-DD format.";
    }
    if (!form.is_current && form.end_date && form.end_date.trim()) {
      if (!isValidDateFormat(form.end_date)) {
        next.end_date = "Use YYYY-MM or YYYY-MM-DD format.";
      } else if (
        form.start_date.trim() &&
        isValidDateFormat(form.start_date) &&
        !isDateNotBefore(form.start_date, form.end_date)
      ) {
        next.end_date = "End date cannot be earlier than start date.";
      }
    }
    if (Object.keys(next).length > 0) {
      setErrors(next);
      return;
    }
    await onSubmit({
      ...form,
      end_date: form.is_current ? null : form.end_date?.trim() || null,
    });
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {serverError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {serverError}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <TextInput
          id="emp-employer"
          label="Employer"
          required
          value={form.employer}
          onChange={(v) => {
            setForm((p) => ({ ...p, employer: v }));
            setErrors((p) => ({ ...p, employer: "" }));
          }}
          error={mergedErrors.employer}
          placeholder="AlpenTech AG"
        />
        <TextInput
          id="emp-position"
          label="Position / Role"
          required
          value={form.position}
          onChange={(v) => {
            setForm((p) => ({ ...p, position: v }));
            setErrors((p) => ({ ...p, position: "" }));
          }}
          error={mergedErrors.position}
          placeholder="Senior Backend Engineer"
        />
        <TextInput
          id="emp-location"
          label="Location"
          value={form.location}
          onChange={(v) => setForm((p) => ({ ...p, location: v }))}
          placeholder="Munich, Germany"
        />
        <SelectInput
          id="emp-type"
          label="Employment Type"
          value={form.employment_type}
          onChange={(v) => setForm((p) => ({ ...p, employment_type: v }))}
          options={EMPLOYMENT_TYPE_OPTIONS}
        />
        <TextInput
          id="emp-start"
          label="Start Date"
          required
          value={form.start_date}
          onChange={(v) => {
            setForm((p) => ({ ...p, start_date: v }));
            setErrors((p) => ({ ...p, start_date: "" }));
          }}
          error={mergedErrors.start_date}
          hint="YYYY-MM or YYYY-MM-DD"
          placeholder="2022-09"
        />
        <div className="space-y-2">
          <TextInput
            id="emp-end"
            label="End Date"
            value={form.end_date ?? ""}
            disabled={form.is_current}
            onChange={(v) => {
              setForm((p) => ({ ...p, end_date: v }));
              setErrors((p) => ({ ...p, end_date: "" }));
            }}
            error={mergedErrors.end_date}
            placeholder={form.is_current ? "Present" : "2024-11"}
          />
          <label className="inline-flex items-center gap-2 text-xs text-slate-700">
            <input
              type="checkbox"
              checked={form.is_current}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  is_current: e.target.checked,
                  end_date: e.target.checked ? null : p.end_date,
                }))
              }
              className="rounded border-slate-300"
            />
            <span>I currently work here</span>
          </label>
        </div>
      </div>

      <BulletListInput
        id="emp-resp"
        label="Responsibilities"
        items={form.responsibilities}
        onChange={(items) => setForm((p) => ({ ...p, responsibilities: items }))}
        placeholder="e.g., Designed and maintained payment reconciliation APIs"
      />

      <BulletListInput
        id="emp-ach"
        label="Achievements"
        items={form.achievements}
        onChange={(items) => setForm((p) => ({ ...p, achievements: items }))}
        placeholder="e.g., Reduced p99 API latency by 35%"
      />

      <TagListInput
        id="emp-tech"
        label="Technologies"
        items={form.technologies}
        onChange={(items) => setForm((p) => ({ ...p, technologies: items }))}
        placeholder="e.g., Python, FastAPI, PostgreSQL"
      />

      <FormFooter
        isBusy={isBusy}
        isEditing={Boolean(editingItem)}
        onCancel={onCancel}
        label="Employment"
      />
    </form>
  );
}

export function EmploymentSection({
  items,
  onChange,
  onStatusChange,
}: {
  items: EmploymentEntry[];
  onChange: (items: EmploymentEntry[]) => void;
  onStatusChange: (status: SaveIndicatorState, message?: string | null) => void;
}) {
  return (
    <ListSectionShell
      slug="employments"
      singularLabel="Employment"
      emptyTitle="No employment history added"
      emptyDescription="Record each verified position with dates, responsibilities, measurable achievements, and technologies."
      items={items}
      onItemsChange={onChange}
      onStatusChange={onStatusChange}
      renderForm={(props) => <EmploymentForm {...props} />}
      renderSummary={(item) => (
        <div>
          <h4 className="text-sm font-semibold text-slate-900">
            {item.position} · <span className="font-medium text-slate-700">{item.employer}</span>
          </h4>
          <p className="mt-0.5 text-xs text-slate-500">
            {item.start_date} – {item.is_current ? "Present" : item.end_date || "—"}
            {item.location ? ` · ${item.location}` : ""} ·{" "}
            {EMPLOYMENT_TYPE_LABELS[item.employment_type]}
          </p>
          {item.responsibilities.length > 0 ? (
            <ul className="mt-2 list-disc space-y-0.5 pl-4 text-xs text-slate-600">
              {item.responsibilities.map((r) => (
                <li key={r}>{r}</li>
              ))}
            </ul>
          ) : null}
          {item.achievements.length > 0 ? (
            <div className="mt-2">
              <p className="text-[11px] font-medium text-slate-500">Achievements</p>
              <ul className="mt-0.5 list-disc space-y-0.5 pl-4 text-xs text-slate-700">
                {item.achievements.map((a) => (
                  <li key={a}>{a}</li>
                ))}
              </ul>
            </div>
          ) : null}
          <ChipRow items={item.technologies} />
        </div>
      )}
    />
  );
}

// ------------------------------------------------------------------
// 4. Education
// ------------------------------------------------------------------
function EducationForm({
  editingItem,
  onCancel,
  onSubmit,
  isBusy,
  serverFieldErrors,
  serverError,
}: FormRendererProps<EducationEntry>) {
  const [form, setForm] = useState<EducationPayload>(() =>
    editingItem
      ? {
          institution: editingItem.institution,
          degree: editingItem.degree,
          field_of_study: editingItem.field_of_study,
          start_date: editingItem.start_date,
          end_date: editingItem.end_date,
          is_current: editingItem.is_current,
          grade: editingItem.grade,
          coursework: editingItem.coursework,
        }
      : {
          institution: "",
          degree: "",
          field_of_study: "",
          start_date: "",
          end_date: null,
          is_current: false,
          grade: "",
          coursework: [],
        }
  );
  const [errors, setErrors] = useState<FieldErrors>({});
  const mergedErrors = { ...serverFieldErrors, ...errors };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const next: FieldErrors = {};
    if (!form.institution.trim()) next.institution = "Institution is required.";
    if (!form.degree.trim()) next.degree = "Degree is required.";
    if (!form.field_of_study.trim()) next.field_of_study = "Field of study is required.";
    if (!form.start_date.trim()) {
      next.start_date = "Start date is required.";
    } else if (!isValidDateFormat(form.start_date)) {
      next.start_date = "Use YYYY-MM or YYYY-MM-DD format.";
    }
    if (!form.is_current && form.end_date && form.end_date.trim()) {
      if (!isValidDateFormat(form.end_date)) {
        next.end_date = "Use YYYY-MM or YYYY-MM-DD format.";
      } else if (
        form.start_date.trim() &&
        isValidDateFormat(form.start_date) &&
        !isDateNotBefore(form.start_date, form.end_date)
      ) {
        next.end_date = "End date cannot be earlier than start date.";
      }
    }
    if (Object.keys(next).length > 0) {
      setErrors(next);
      return;
    }
    await onSubmit({
      ...form,
      end_date: form.is_current ? null : form.end_date?.trim() || null,
    });
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {serverError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {serverError}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <TextInput
          id="edu-inst"
          label="Institution"
          required
          value={form.institution}
          onChange={(v) => {
            setForm((p) => ({ ...p, institution: v }));
            setErrors((p) => ({ ...p, institution: "" }));
          }}
          error={mergedErrors.institution}
          placeholder="Technische Universität München"
        />
        <TextInput
          id="edu-degree"
          label="Degree"
          required
          value={form.degree}
          onChange={(v) => {
            setForm((p) => ({ ...p, degree: v }));
            setErrors((p) => ({ ...p, degree: "" }));
          }}
          error={mergedErrors.degree}
          placeholder="M.Sc."
        />
        <TextInput
          id="edu-field"
          label="Field of Study"
          required
          value={form.field_of_study}
          onChange={(v) => {
            setForm((p) => ({ ...p, field_of_study: v }));
            setErrors((p) => ({ ...p, field_of_study: "" }));
          }}
          error={mergedErrors.field_of_study}
          placeholder="Computer Science"
        />
        <TextInput
          id="edu-grade"
          label="Grade / GPA"
          value={form.grade}
          onChange={(v) => setForm((p) => ({ ...p, grade: v }))}
          placeholder="1.3 (mit Auszeichnung)"
        />
        <TextInput
          id="edu-start"
          label="Start Date"
          required
          value={form.start_date}
          onChange={(v) => {
            setForm((p) => ({ ...p, start_date: v }));
            setErrors((p) => ({ ...p, start_date: "" }));
          }}
          error={mergedErrors.start_date}
          hint="YYYY-MM or YYYY-MM-DD"
          placeholder="2016-10"
        />
        <div className="space-y-2">
          <TextInput
            id="edu-end"
            label="End Date"
            value={form.end_date ?? ""}
            disabled={form.is_current}
            onChange={(v) => {
              setForm((p) => ({ ...p, end_date: v }));
              setErrors((p) => ({ ...p, end_date: "" }));
            }}
            error={mergedErrors.end_date}
            placeholder={form.is_current ? "Present" : "2019-03"}
          />
          <label className="inline-flex items-center gap-2 text-xs text-slate-700">
            <input
              type="checkbox"
              checked={form.is_current}
              onChange={(e) =>
                setForm((p) => ({
                  ...p,
                  is_current: e.target.checked,
                  end_date: e.target.checked ? null : p.end_date,
                }))
              }
              className="rounded border-slate-300"
            />
            <span>Currently enrolled</span>
          </label>
        </div>
      </div>

      <TagListInput
        id="edu-coursework"
        label="Relevant Coursework & Thesis"
        items={form.coursework}
        onChange={(items) => setForm((p) => ({ ...p, coursework: items }))}
        placeholder="e.g., Distributed Systems, Master Thesis: ..."
      />

      <FormFooter
        isBusy={isBusy}
        isEditing={Boolean(editingItem)}
        onCancel={onCancel}
        label="Education"
      />
    </form>
  );
}

export function EducationSection({
  items,
  onChange,
  onStatusChange,
}: {
  items: EducationEntry[];
  onChange: (items: EducationEntry[]) => void;
  onStatusChange: (status: SaveIndicatorState, message?: string | null) => void;
}) {
  return (
    <ListSectionShell
      slug="educations"
      singularLabel="Education"
      emptyTitle="No education entries added"
      emptyDescription="Add universities, vocational training (Ausbildung), degrees, grades, and relevant coursework."
      items={items}
      onItemsChange={onChange}
      onStatusChange={onStatusChange}
      renderForm={(props) => <EducationForm {...props} />}
      renderSummary={(item) => (
        <div>
          <h4 className="text-sm font-semibold text-slate-900">
            {item.degree} in {item.field_of_study}
          </h4>
          <p className="mt-0.5 text-xs text-slate-500">
            {item.institution} · {item.start_date} –{" "}
            {item.is_current ? "Present" : item.end_date || "—"}
            {item.grade ? ` · Grade: ${item.grade}` : ""}
          </p>
          <ChipRow items={item.coursework} />
        </div>
      )}
    />
  );
}

// ------------------------------------------------------------------
// 5. Technical Skills
// ------------------------------------------------------------------
const SKILL_PROFICIENCY_OPTIONS: Array<{ value: SkillProficiency; label: string }> = [
  { value: "beginner", label: "Beginner" },
  { value: "intermediate", label: "Intermediate" },
  { value: "advanced", label: "Advanced" },
  { value: "expert", label: "Expert" },
];

function TechnicalSkillForm({
  editingItem,
  onCancel,
  onSubmit,
  isBusy,
  serverFieldErrors,
  serverError,
}: FormRendererProps<TechnicalSkillEntry>) {
  const [form, setForm] = useState<TechnicalSkillPayload>(() =>
    editingItem
      ? {
          name: editingItem.name,
          category: editingItem.category,
          proficiency: editingItem.proficiency,
          years_experience: editingItem.years_experience,
        }
      : {
          name: "",
          category: "Languages",
          proficiency: "intermediate",
          years_experience: null,
        }
  );
  const [yearsText, setYearsText] = useState(() =>
    editingItem?.years_experience != null ? String(editingItem.years_experience) : ""
  );
  const [errors, setErrors] = useState<FieldErrors>({});
  const mergedErrors = { ...serverFieldErrors, ...errors };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const next: FieldErrors = {};
    if (!form.name.trim()) next.name = "Skill name is required.";
    if (!form.category.trim()) next.category = "Category is required.";
    let parsedYears: number | null = null;
    if (yearsText.trim()) {
      const n = Number(yearsText);
      if (Number.isNaN(n) || n < 0 || n > 70) {
        next.years_experience = "Enter a number between 0 and 70.";
      } else {
        parsedYears = n;
      }
    }
    if (Object.keys(next).length > 0) {
      setErrors(next);
      return;
    }
    await onSubmit({ ...form, years_experience: parsedYears });
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {serverError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {serverError}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <TextInput
          id="ts-name"
          label="Skill Name"
          required
          value={form.name}
          onChange={(v) => {
            setForm((p) => ({ ...p, name: v }));
            setErrors((p) => ({ ...p, name: "" }));
          }}
          error={mergedErrors.name}
          placeholder="TypeScript"
        />
        <TextInput
          id="ts-category"
          label="Category"
          required
          value={form.category}
          onChange={(v) => {
            setForm((p) => ({ ...p, category: v }));
            setErrors((p) => ({ ...p, category: "" }));
          }}
          error={mergedErrors.category}
          placeholder="Languages / Frameworks / Cloud"
        />
        <SelectInput
          id="ts-proficiency"
          label="Proficiency"
          value={form.proficiency}
          onChange={(v) => setForm((p) => ({ ...p, proficiency: v }))}
          options={SKILL_PROFICIENCY_OPTIONS}
        />
        <TextInput
          id="ts-years"
          label="Years of Experience"
          type="number"
          value={yearsText}
          onChange={(v) => {
            setYearsText(v);
            setErrors((p) => ({ ...p, years_experience: "" }));
          }}
          error={mergedErrors.years_experience}
          placeholder="5"
        />
      </div>

      <FormFooter
        isBusy={isBusy}
        isEditing={Boolean(editingItem)}
        onCancel={onCancel}
        label="Skill"
      />
    </form>
  );
}

export function TechnicalSkillsSection({
  items,
  onChange,
  onStatusChange,
}: {
  items: TechnicalSkillEntry[];
  onChange: (items: TechnicalSkillEntry[]) => void;
  onStatusChange: (status: SaveIndicatorState, message?: string | null) => void;
}) {
  return (
    <ListSectionShell
      slug="technical-skills"
      singularLabel="Technical Skill"
      emptyTitle="No technical skills added"
      emptyDescription="Catalog verified programming languages, frameworks, tools, and domain technologies."
      items={items}
      onItemsChange={onChange}
      onStatusChange={onStatusChange}
      renderForm={(props) => <TechnicalSkillForm {...props} />}
      renderSummary={(item) => (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-semibold text-slate-900">{item.name}</span>
          <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] text-slate-600">
            {item.category}
          </span>
          <span className="text-xs capitalize text-slate-500">
            {item.proficiency}
            {item.years_experience !== null ? ` · ${item.years_experience} yrs` : ""}
          </span>
        </div>
      )}
    />
  );
}

// ------------------------------------------------------------------
// 6. Soft Skills
// ------------------------------------------------------------------
function SoftSkillForm({
  editingItem,
  onCancel,
  onSubmit,
  isBusy,
  serverFieldErrors,
  serverError,
}: FormRendererProps<SoftSkillEntry>) {
  const [form, setForm] = useState<SoftSkillPayload>(() =>
    editingItem
      ? { name: editingItem.name, description: editingItem.description }
      : { name: "", description: "" }
  );
  const [errors, setErrors] = useState<FieldErrors>({});
  const mergedErrors = { ...serverFieldErrors, ...errors };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) {
      setErrors({ name: "Skill name is required." });
      return;
    }
    await onSubmit(form);
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {serverError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {serverError}
        </div>
      ) : null}

      <TextInput
        id="ss-name"
        label="Soft Skill"
        required
        value={form.name}
        onChange={(v) => {
          setForm((p) => ({ ...p, name: v }));
          setErrors({});
        }}
        error={mergedErrors.name}
        placeholder="Cross-functional Stakeholder Alignment"
      />
      <TextAreaInput
        id="ss-desc"
        label="Context / Evidence"
        rows={3}
        value={form.description}
        onChange={(v) => setForm((p) => ({ ...p, description: v }))}
        placeholder="Optional brief evidence of how you apply this skill..."
      />

      <FormFooter
        isBusy={isBusy}
        isEditing={Boolean(editingItem)}
        onCancel={onCancel}
        label="Soft Skill"
      />
    </form>
  );
}

export function SoftSkillsSection({
  items,
  onChange,
  onStatusChange,
}: {
  items: SoftSkillEntry[];
  onChange: (items: SoftSkillEntry[]) => void;
  onStatusChange: (status: SaveIndicatorState, message?: string | null) => void;
}) {
  return (
    <ListSectionShell
      slug="soft-skills"
      singularLabel="Soft Skill"
      emptyTitle="No soft skills added"
      emptyDescription="Document communication, leadership, mentoring, and collaboration strengths with concrete context."
      items={items}
      onItemsChange={onChange}
      onStatusChange={onStatusChange}
      renderForm={(props) => <SoftSkillForm {...props} />}
      renderSummary={(item) => (
        <div>
          <h4 className="text-sm font-semibold text-slate-900">{item.name}</h4>
          {item.description ? (
            <p className="mt-1 text-xs text-slate-600">{item.description}</p>
          ) : null}
        </div>
      )}
    />
  );
}

// ------------------------------------------------------------------
// 7. Projects
// ------------------------------------------------------------------
function ProjectForm({
  editingItem,
  onCancel,
  onSubmit,
  isBusy,
  serverFieldErrors,
  serverError,
}: FormRendererProps<ProjectEntry>) {
  const [form, setForm] = useState<ProjectPayload>(() =>
    editingItem
      ? {
          name: editingItem.name,
          description: editingItem.description,
          technologies: editingItem.technologies,
          role: editingItem.role,
          achievements: editingItem.achievements,
          url: editingItem.url,
          start_date: editingItem.start_date,
          end_date: editingItem.end_date,
        }
      : {
          name: "",
          description: "",
          technologies: [],
          role: "",
          achievements: [],
          url: "",
          start_date: null,
          end_date: null,
        }
  );
  const [errors, setErrors] = useState<FieldErrors>({});
  const mergedErrors = { ...serverFieldErrors, ...errors };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const next: FieldErrors = {};
    if (!form.name.trim()) next.name = "Project name is required.";
    if (!form.description.trim()) next.description = "Description is required.";
    if (!isValidOptionalUrl(form.url)) {
      next.url = "URL must start with http:// or https://.";
    }
    if (form.start_date && form.start_date.trim() && !isValidDateFormat(form.start_date)) {
      next.start_date = "Use YYYY-MM or YYYY-MM-DD format.";
    }
    if (form.end_date && form.end_date.trim()) {
      if (!isValidDateFormat(form.end_date)) {
        next.end_date = "Use YYYY-MM or YYYY-MM-DD format.";
      } else if (
        form.start_date &&
        isValidDateFormat(form.start_date) &&
        !isDateNotBefore(form.start_date, form.end_date)
      ) {
        next.end_date = "End date cannot be earlier than start date.";
      }
    }
    if (Object.keys(next).length > 0) {
      setErrors(next);
      return;
    }
    await onSubmit({
      ...form,
      start_date: form.start_date?.trim() || null,
      end_date: form.end_date?.trim() || null,
    });
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {serverError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {serverError}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <TextInput
          id="proj-name"
          label="Project Name"
          required
          value={form.name}
          onChange={(v) => {
            setForm((p) => ({ ...p, name: v }));
            setErrors((p) => ({ ...p, name: "" }));
          }}
          error={mergedErrors.name}
          placeholder="OpenInvoice EU"
        />
        <TextInput
          id="proj-role"
          label="Your Role"
          value={form.role}
          onChange={(v) => setForm((p) => ({ ...p, role: v }))}
          placeholder="Creator & Maintainer"
        />
        <TextInput
          id="proj-url"
          label="Project URL"
          type="url"
          value={form.url}
          onChange={(v) => {
            setForm((p) => ({ ...p, url: v }));
            setErrors((p) => ({ ...p, url: "" }));
          }}
          error={mergedErrors.url}
          placeholder="https://github.com/..."
        />
        <div className="grid grid-cols-2 gap-3">
          <TextInput
            id="proj-start"
            label="Start Date"
            value={form.start_date ?? ""}
            onChange={(v) => {
              setForm((p) => ({ ...p, start_date: v }));
              setErrors((p) => ({ ...p, start_date: "" }));
            }}
            error={mergedErrors.start_date}
            placeholder="2024-01"
          />
          <TextInput
            id="proj-end"
            label="End Date"
            value={form.end_date ?? ""}
            onChange={(v) => {
              setForm((p) => ({ ...p, end_date: v }));
              setErrors((p) => ({ ...p, end_date: "" }));
            }}
            error={mergedErrors.end_date}
            placeholder="2024-08"
          />
        </div>
      </div>

      <TextAreaInput
        id="proj-desc"
        label="Description"
        required
        rows={3}
        value={form.description}
        onChange={(v) => {
          setForm((p) => ({ ...p, description: v }));
          setErrors((p) => ({ ...p, description: "" }));
        }}
        error={mergedErrors.description}
        placeholder="Describe what the project solves and your scope of work..."
      />

      <BulletListInput
        id="proj-ach"
        label="Key Achievements"
        items={form.achievements}
        onChange={(items) => setForm((p) => ({ ...p, achievements: items }))}
        placeholder="e.g., Adopted by 120+ European SMEs"
      />

      <TagListInput
        id="proj-tech"
        label="Technologies"
        items={form.technologies}
        onChange={(items) => setForm((p) => ({ ...p, technologies: items }))}
        placeholder="e.g., Rust, TypeScript, SQLite"
      />

      <FormFooter
        isBusy={isBusy}
        isEditing={Boolean(editingItem)}
        onCancel={onCancel}
        label="Project"
      />
    </form>
  );
}

export function ProjectsSection({
  items,
  onChange,
  onStatusChange,
}: {
  items: ProjectEntry[];
  onChange: (items: ProjectEntry[]) => void;
  onStatusChange: (status: SaveIndicatorState, message?: string | null) => void;
}) {
  return (
    <ListSectionShell
      slug="projects"
      singularLabel="Project"
      emptyTitle="No projects added"
      emptyDescription="Showcase open-source work, case studies, or significant initiatives with technologies, outcomes, and links."
      items={items}
      onItemsChange={onChange}
      onStatusChange={onStatusChange}
      renderForm={(props) => <ProjectForm {...props} />}
      renderSummary={(item) => (
        <div>
          <div className="flex flex-wrap items-baseline gap-2">
            <h4 className="text-sm font-semibold text-slate-900">{item.name}</h4>
            {item.role ? (
              <span className="text-xs text-slate-500">· {item.role}</span>
            ) : null}
          </div>
          {item.start_date || item.url ? (
            <p className="mt-0.5 text-xs text-slate-500">
              {item.start_date
                ? `${item.start_date}${item.end_date ? ` – ${item.end_date}` : ""}`
                : ""}
              {item.start_date && item.url ? " · " : ""}
              {item.url ? item.url : ""}
            </p>
          ) : null}
          <p className="mt-1.5 text-xs text-slate-600">{item.description}</p>
          {item.achievements.length > 0 ? (
            <ul className="mt-2 list-disc space-y-0.5 pl-4 text-xs text-slate-700">
              {item.achievements.map((a) => (
                <li key={a}>{a}</li>
              ))}
            </ul>
          ) : null}
          <ChipRow items={item.technologies} />
        </div>
      )}
    />
  );
}

// ------------------------------------------------------------------
// 8. Certifications
// ------------------------------------------------------------------
function CertificationForm({
  editingItem,
  onCancel,
  onSubmit,
  isBusy,
  serverFieldErrors,
  serverError,
}: FormRendererProps<CertificationEntry>) {
  const [form, setForm] = useState<CertificationPayload>(() =>
    editingItem
      ? {
          name: editingItem.name,
          issuer: editingItem.issuer,
          issue_date: editingItem.issue_date,
          expiry_date: editingItem.expiry_date,
          credential_id: editingItem.credential_id,
          credential_url: editingItem.credential_url,
        }
      : {
          name: "",
          issuer: "",
          issue_date: null,
          expiry_date: null,
          credential_id: "",
          credential_url: "",
        }
  );
  const [errors, setErrors] = useState<FieldErrors>({});
  const mergedErrors = { ...serverFieldErrors, ...errors };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const next: FieldErrors = {};
    if (!form.name.trim()) next.name = "Certification name is required.";
    if (!form.issuer.trim()) next.issuer = "Issuer is required.";
    if (form.issue_date && form.issue_date.trim() && !isValidDateFormat(form.issue_date)) {
      next.issue_date = "Use YYYY-MM or YYYY-MM-DD format.";
    }
    if (form.expiry_date && form.expiry_date.trim()) {
      if (!isValidDateFormat(form.expiry_date)) {
        next.expiry_date = "Use YYYY-MM or YYYY-MM-DD format.";
      } else if (
        form.issue_date &&
        isValidDateFormat(form.issue_date) &&
        !isDateNotBefore(form.issue_date, form.expiry_date)
      ) {
        next.expiry_date = "Expiry date cannot be earlier than issue date.";
      }
    }
    if (!isValidOptionalUrl(form.credential_url)) {
      next.credential_url = "URL must start with http:// or https://.";
    }
    if (Object.keys(next).length > 0) {
      setErrors(next);
      return;
    }
    await onSubmit({
      ...form,
      issue_date: form.issue_date?.trim() || null,
      expiry_date: form.expiry_date?.trim() || null,
    });
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {serverError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {serverError}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <TextInput
          id="cert-name"
          label="Certification Name"
          required
          value={form.name}
          onChange={(v) => {
            setForm((p) => ({ ...p, name: v }));
            setErrors((p) => ({ ...p, name: "" }));
          }}
          error={mergedErrors.name}
          placeholder="AWS Certified Solutions Architect"
        />
        <TextInput
          id="cert-issuer"
          label="Issuing Organization"
          required
          value={form.issuer}
          onChange={(v) => {
            setForm((p) => ({ ...p, issuer: v }));
            setErrors((p) => ({ ...p, issuer: "" }));
          }}
          error={mergedErrors.issuer}
          placeholder="Amazon Web Services"
        />
        <TextInput
          id="cert-issue"
          label="Issue Date"
          value={form.issue_date ?? ""}
          onChange={(v) => {
            setForm((p) => ({ ...p, issue_date: v }));
            setErrors((p) => ({ ...p, issue_date: "" }));
          }}
          error={mergedErrors.issue_date}
          placeholder="2023-05"
        />
        <TextInput
          id="cert-expiry"
          label="Expiry Date"
          value={form.expiry_date ?? ""}
          onChange={(v) => {
            setForm((p) => ({ ...p, expiry_date: v }));
            setErrors((p) => ({ ...p, expiry_date: "" }));
          }}
          error={mergedErrors.expiry_date}
          placeholder="2026-05"
        />
        <TextInput
          id="cert-id"
          label="Credential ID"
          value={form.credential_id}
          onChange={(v) => setForm((p) => ({ ...p, credential_id: v }))}
          placeholder="CERT-12345"
        />
        <TextInput
          id="cert-url"
          label="Verification URL"
          type="url"
          value={form.credential_url}
          onChange={(v) => {
            setForm((p) => ({ ...p, credential_url: v }));
            setErrors((p) => ({ ...p, credential_url: "" }));
          }}
          error={mergedErrors.credential_url}
          placeholder="https://..."
        />
      </div>

      <FormFooter
        isBusy={isBusy}
        isEditing={Boolean(editingItem)}
        onCancel={onCancel}
        label="Certification"
      />
    </form>
  );
}

export function CertificationsSection({
  items,
  onChange,
  onStatusChange,
}: {
  items: CertificationEntry[];
  onChange: (items: CertificationEntry[]) => void;
  onStatusChange: (status: SaveIndicatorState, message?: string | null) => void;
}) {
  return (
    <ListSectionShell
      slug="certifications"
      singularLabel="Certification"
      emptyTitle="No certifications added"
      emptyDescription="Track professional licenses, cloud/security certifications, and Weiterbildung credentials."
      items={items}
      onItemsChange={onChange}
      onStatusChange={onStatusChange}
      renderForm={(props) => <CertificationForm {...props} />}
      renderSummary={(item) => (
        <div>
          <h4 className="text-sm font-semibold text-slate-900">{item.name}</h4>
          <p className="mt-0.5 text-xs text-slate-500">
            {item.issuer}
            {item.issue_date ? ` · Issued ${item.issue_date}` : ""}
            {item.expiry_date ? ` · Expires ${item.expiry_date}` : ""}
            {item.credential_id ? ` · ID: ${item.credential_id}` : ""}
          </p>
        </div>
      )}
    />
  );
}

// ------------------------------------------------------------------
// 9. Languages
// ------------------------------------------------------------------
const LANGUAGE_LEVEL_OPTIONS: Array<{ value: LanguageProficiency; label: string }> = [
  { value: "Native", label: "Native (Muttersprache)" },
  { value: "C2", label: "C2 — Mastery" },
  { value: "C1", label: "C1 — Advanced (Verhandlungssicher)" },
  { value: "B2", label: "B2 — Upper Intermediate (Fließend)" },
  { value: "B1", label: "B1 — Intermediate (Gute Kenntnisse)" },
  { value: "A2", label: "A2 — Elementary (Grundkenntnisse)" },
  { value: "A1", label: "A1 — Beginner" },
];

function LanguageForm({
  editingItem,
  onCancel,
  onSubmit,
  isBusy,
  serverFieldErrors,
  serverError,
}: FormRendererProps<LanguageEntry>) {
  const [form, setForm] = useState<LanguagePayload>(() =>
    editingItem
      ? {
          language: editingItem.language,
          proficiency_level: editingItem.proficiency_level,
          notes: editingItem.notes,
        }
      : {
          language: "",
          proficiency_level: "B2",
          notes: "",
        }
  );
  const [errors, setErrors] = useState<FieldErrors>({});
  const mergedErrors = { ...serverFieldErrors, ...errors };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.language.trim()) {
      setErrors({ language: "Language is required." });
      return;
    }
    await onSubmit(form);
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {serverError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {serverError}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <TextInput
          id="lang-name"
          label="Language"
          required
          value={form.language}
          onChange={(v) => {
            setForm((p) => ({ ...p, language: v }));
            setErrors({});
          }}
          error={mergedErrors.language}
          placeholder="German (Deutsch)"
        />
        <SelectInput
          id="lang-level"
          label="Proficiency Level (CEFR)"
          required
          value={form.proficiency_level}
          onChange={(v) => setForm((p) => ({ ...p, proficiency_level: v }))}
          options={LANGUAGE_LEVEL_OPTIONS}
        />
      </div>

      <TextInput
        id="lang-notes"
        label="Certificate / Notes"
        value={form.notes}
        onChange={(v) => setForm((p) => ({ ...p, notes: v }))}
        placeholder="e.g., Goethe-Zertifikat C1 / TestDaF"
      />

      <FormFooter
        isBusy={isBusy}
        isEditing={Boolean(editingItem)}
        onCancel={onCancel}
        label="Language"
      />
    </form>
  );
}

export function LanguagesSection({
  items,
  onChange,
  onStatusChange,
}: {
  items: LanguageEntry[];
  onChange: (items: LanguageEntry[]) => void;
  onStatusChange: (status: SaveIndicatorState, message?: string | null) => void;
}) {
  return (
    <ListSectionShell
      slug="languages"
      singularLabel="Language"
      emptyTitle="No languages added"
      emptyDescription="Record languages and CEFR levels (A1–C2 or Native) expected on German and European resumes."
      items={items}
      onItemsChange={onChange}
      onStatusChange={onStatusChange}
      renderForm={(props) => <LanguageForm {...props} />}
      renderSummary={(item) => (
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-semibold text-slate-900">{item.language}</span>
          <span className="rounded-md border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700">
            {item.proficiency_level}
          </span>
          {item.notes ? (
            <span className="text-xs text-slate-500">· {item.notes}</span>
          ) : null}
        </div>
      )}
    />
  );
}

// ------------------------------------------------------------------
// 10. Achievements
// ------------------------------------------------------------------
function AchievementForm({
  editingItem,
  onCancel,
  onSubmit,
  isBusy,
  serverFieldErrors,
  serverError,
}: FormRendererProps<AchievementEntry>) {
  const [form, setForm] = useState<AchievementPayload>(() =>
    editingItem
      ? {
          title: editingItem.title,
          issuer: editingItem.issuer,
          date: editingItem.date,
          description: editingItem.description,
        }
      : {
          title: "",
          issuer: "",
          date: null,
          description: "",
        }
  );
  const [errors, setErrors] = useState<FieldErrors>({});
  const mergedErrors = { ...serverFieldErrors, ...errors };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const next: FieldErrors = {};
    if (!form.title.trim()) next.title = "Achievement title is required.";
    if (form.date && form.date.trim() && !isValidDateFormat(form.date)) {
      next.date = "Use YYYY-MM or YYYY-MM-DD format.";
    }
    if (Object.keys(next).length > 0) {
      setErrors(next);
      return;
    }
    await onSubmit({
      ...form,
      date: form.date?.trim() || null,
    });
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4">
      {serverError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-700">
          {serverError}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <TextInput
          id="ach-title"
          label="Title"
          required
          value={form.title}
          onChange={(v) => {
            setForm((p) => ({ ...p, title: v }));
            setErrors((p) => ({ ...p, title: "" }));
          }}
          error={mergedErrors.title}
          placeholder="Speaker at PyCon DE"
        />
        <TextInput
          id="ach-issuer"
          label="Organization / Event"
          value={form.issuer}
          onChange={(v) => setForm((p) => ({ ...p, issuer: v }))}
          placeholder="PyCon DE & PyData"
        />
        <TextInput
          id="ach-date"
          label="Date"
          value={form.date ?? ""}
          onChange={(v) => {
            setForm((p) => ({ ...p, date: v }));
            setErrors((p) => ({ ...p, date: "" }));
          }}
          error={mergedErrors.date}
          hint="YYYY-MM or YYYY-MM-DD"
          placeholder="2024-04"
        />
      </div>

      <TextAreaInput
        id="ach-desc"
        label="Details"
        rows={3}
        value={form.description}
        onChange={(v) => setForm((p) => ({ ...p, description: v }))}
        placeholder="Brief description of the recognition, publication, or scholarship..."
      />

      <FormFooter
        isBusy={isBusy}
        isEditing={Boolean(editingItem)}
        onCancel={onCancel}
        label="Achievement"
      />
    </form>
  );
}

export function AchievementsSection({
  items,
  onChange,
  onStatusChange,
}: {
  items: AchievementEntry[];
  onChange: (items: AchievementEntry[]) => void;
  onStatusChange: (status: SaveIndicatorState, message?: string | null) => void;
}) {
  return (
    <ListSectionShell
      slug="achievements"
      singularLabel="Achievement"
      emptyTitle="No achievements added"
      emptyDescription="Add awards, scholarships, patents, talks, or publications."
      items={items}
      onItemsChange={onChange}
      onStatusChange={onStatusChange}
      renderForm={(props) => <AchievementForm {...props} />}
      renderSummary={(item) => (
        <div>
          <h4 className="text-sm font-semibold text-slate-900">{item.title}</h4>
          {item.issuer || item.date ? (
            <p className="mt-0.5 text-xs text-slate-500">
              {item.issuer}
              {item.issuer && item.date ? " · " : ""}
              {item.date}
            </p>
          ) : null}
          {item.description ? (
            <p className="mt-1 text-xs text-slate-600">{item.description}</p>
          ) : null}
        </div>
      )}
    />
  );
}
