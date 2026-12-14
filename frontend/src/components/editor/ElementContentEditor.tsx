import { ArrowDown, ArrowUp, Plus, Trash2 } from "lucide-react";
import { useState } from "react";
import type { ResumeElement } from "../../api/types";

interface ElementContentEditorProps {
  element: ResumeElement;
  onChange: (updated: ResumeElement, coalesceKey?: string) => void;
}

function getFieldStr(element: ResumeElement, key: string): string {
  const val = element.content.fields[key];
  return typeof val === "string" ? val : "";
}

function getFieldList(element: ResumeElement, key: string): string {
  const val = element.content.fields[key];
  return Array.isArray(val) ? val.map(String).join(", ") : "";
}

function BulletsEditor({
  label,
  items,
  onChange,
}: {
  label: string;
  items: string[];
  onChange: (nextItems: string[], coalesceKey?: string) => void;
}) {
  const [draft, setDraft] = useState("");

  const addBullet = () => {
    const cleaned = draft.trim();
    if (!cleaned) return;
    onChange([...items, cleaned]);
    setDraft("");
  };

  return (
    <div className="space-y-2">
      <p className="text-[11px] font-medium text-slate-700">{label}</p>
      <div className="flex gap-1.5">
        <input
          type="text"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") {
              e.preventDefault();
              addBullet();
            }
          }}
          placeholder="Add bullet point..."
          className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
        />
        <button
          type="button"
          onClick={addBullet}
          className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
        >
          <Plus className="h-3.5 w-3.5" />
          <span>Add</span>
        </button>
      </div>

      {items.length > 0 ? (
        <div className="space-y-1.5">
          {items.map((item, idx) => (
            <div key={idx} className="flex items-center gap-1">
              <input
                type="text"
                value={item}
                aria-label={`Bullet ${idx + 1}`}
                onChange={(e) => {
                  const next = [...items];
                  next[idx] = e.target.value;
                  onChange(next, `bullet-${idx}`);
                }}
                className="min-w-0 flex-1 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs"
              />
              <button
                type="button"
                disabled={idx === 0}
                onClick={() => {
                  const next = [...items];
                  [next[idx - 1], next[idx]] = [next[idx], next[idx - 1]];
                  onChange(next);
                }}
                aria-label="Move bullet up"
                className="rounded border border-slate-200 p-1 text-slate-500 hover:bg-slate-50 disabled:opacity-35"
              >
                <ArrowUp className="h-3 w-3" />
              </button>
              <button
                type="button"
                disabled={idx === items.length - 1}
                onClick={() => {
                  const next = [...items];
                  [next[idx + 1], next[idx]] = [next[idx], next[idx + 1]];
                  onChange(next);
                }}
                aria-label="Move bullet down"
                className="rounded border border-slate-200 p-1 text-slate-500 hover:bg-slate-50 disabled:opacity-35"
              >
                <ArrowDown className="h-3 w-3" />
              </button>
              <button
                type="button"
                onClick={() => onChange(items.filter((_, i) => i !== idx))}
                aria-label="Delete bullet"
                className="rounded border border-slate-200 p-1 text-slate-500 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-600"
              >
                <Trash2 className="h-3 w-3" />
              </button>
            </div>
          ))}
        </div>
      ) : null}
    </div>
  );
}

export function ElementContentEditor({
  element,
  onChange,
}: ElementContentEditorProps) {
  const updateContent = (
    patch: Partial<ResumeElement["content"]>,
    coalesceKey?: string
  ) => {
    onChange(
      {
        ...element,
        content: { ...element.content, ...patch },
      },
      coalesceKey
    );
  };

  const updateField = (
    fieldKey: string,
    value: unknown,
    coalesceKey?: string
  ) => {
    onChange(
      {
        ...element,
        content: {
          ...element.content,
          fields: {
            ...element.content.fields,
            [fieldKey]: value,
          },
        },
      },
      coalesceKey
    );
  };

  if (element.element_type === "divider") {
    return (
      <p className="text-xs text-slate-500">
        Horizontal divider element. Use formatting controls to adjust margins or
        visibility.
      </p>
    );
  }

  if (element.element_type === "spacer") {
    const heightMm = Number(element.content.fields.height_mm ?? 4);
    return (
      <label className="block space-y-1 text-xs">
        <span className="text-[11px] font-medium text-slate-700">
          Spacer Height (mm)
        </span>
        <input
          type="number"
          min={1}
          max={40}
          step={0.5}
          value={heightMm}
          onChange={(e) =>
            updateField("height_mm", Number(e.target.value) || 4, "spacer-h")
          }
          className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
        />
      </label>
    );
  }

  if (element.element_type === "heading") {
    const isHeaderMain =
      "email" in element.content.fields ||
      "phone" in element.content.fields ||
      "location" in element.content.fields;
    return (
      <div className="space-y-3 text-xs">
        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-slate-700">
            {isHeaderMain ? "Full Name" : "Heading Text"}
          </span>
          <input
            type="text"
            value={element.content.text ?? ""}
            onChange={(e) =>
              updateContent({ text: e.target.value }, `${element.id}-text`)
            }
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
          />
        </label>
        {isHeaderMain ? (
          <>
            <label className="block space-y-1">
              <span className="text-[11px] font-medium text-slate-700">
                Headline / Target Role
              </span>
              <input
                type="text"
                value={element.content.label ?? ""}
                onChange={(e) =>
                  updateContent(
                    { label: e.target.value || null },
                    `${element.id}-label`
                  )
                }
                className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
              />
            </label>
            <div className="grid grid-cols-2 gap-2">
              {(["email", "phone", "location", "linkedin"] as const).map((k) => (
                <label key={k} className="space-y-1">
                  <span className="text-[11px] capitalize text-slate-600">{k}</span>
                  <input
                    type="text"
                    value={getFieldStr(element, k)}
                    onChange={(e) =>
                      updateField(k, e.target.value, `${element.id}-${k}`)
                    }
                    className="w-full rounded-lg border border-slate-200 px-2 py-1 text-xs"
                  />
                </label>
              ))}
            </div>
          </>
        ) : null}
      </div>
    );
  }

  if (element.element_type === "paragraph") {
    return (
      <div className="space-y-3 text-xs">
        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-slate-700">
            Optional Title / Label
          </span>
          <input
            type="text"
            value={element.content.label ?? ""}
            onChange={(e) =>
              updateContent(
                { label: e.target.value || null },
                `${element.id}-label`
              )
            }
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
          />
        </label>
        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-slate-700">Text</span>
          <textarea
            rows={4}
            value={element.content.text ?? ""}
            onChange={(e) =>
              updateContent({ text: e.target.value }, `${element.id}-text`)
            }
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
          />
        </label>
      </div>
    );
  }

  if (element.element_type === "bullet_list") {
    return (
      <div className="space-y-3 text-xs">
        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-slate-700">
            List Label (optional)
          </span>
          <input
            type="text"
            value={element.content.label ?? ""}
            onChange={(e) =>
              updateContent(
                { label: e.target.value || null },
                `${element.id}-label`
              )
            }
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
          />
        </label>
        <BulletsEditor
          label="Bullet Points"
          items={element.content.items}
          onChange={(items, cKey) =>
            updateContent({ items }, cKey ? `${element.id}-${cKey}` : undefined)
          }
        />
      </div>
    );
  }

  if (element.element_type === "experience_item") {
    const isCurrent = Boolean(element.content.fields.is_current);
    return (
      <div className="space-y-3 text-xs">
        <div className="grid grid-cols-2 gap-2">
          <label className="space-y-1">
            <span className="text-[11px] font-medium text-slate-700">Position</span>
            <input
              type="text"
              value={getFieldStr(element, "position")}
              onChange={(e) =>
                updateField("position", e.target.value, `${element.id}-pos`)
              }
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] font-medium text-slate-700">Employer</span>
            <input
              type="text"
              value={getFieldStr(element, "employer")}
              onChange={(e) =>
                updateField("employer", e.target.value, `${element.id}-emp`)
              }
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">Location</span>
            <input
              type="text"
              value={getFieldStr(element, "location")}
              onChange={(e) =>
                updateField("location", e.target.value, `${element.id}-loc`)
              }
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">Start Date</span>
            <input
              type="text"
              value={getFieldStr(element, "start_date")}
              onChange={(e) =>
                updateField("start_date", e.target.value, `${element.id}-sd`)
              }
              placeholder="YYYY-MM"
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">End Date</span>
            <input
              type="text"
              disabled={isCurrent}
              value={isCurrent ? "" : getFieldStr(element, "end_date")}
              onChange={(e) =>
                updateField("end_date", e.target.value || null, `${element.id}-ed`)
              }
              placeholder={isCurrent ? "Present" : "YYYY-MM"}
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs disabled:bg-slate-100"
            />
          </label>
          <label className="flex items-end gap-2 pb-1.5 text-slate-700">
            <input
              type="checkbox"
              checked={isCurrent}
              onChange={(e) => updateField("is_current", e.target.checked)}
            />
            <span>Current role</span>
          </label>
        </div>

        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-slate-700">
            Role Overview (optional)
          </span>
          <textarea
            rows={2}
            value={element.content.text ?? ""}
            onChange={(e) =>
              updateContent(
                { text: e.target.value || null },
                `${element.id}-text`
              )
            }
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
          />
        </label>

        <BulletsEditor
          label="Responsibilities & Achievements"
          items={element.content.items}
          onChange={(items, cKey) =>
            updateContent({ items }, cKey ? `${element.id}-${cKey}` : undefined)
          }
        />

        <label className="block space-y-1">
          <span className="text-[11px] text-slate-600">
            Technologies (comma-separated)
          </span>
          <input
            type="text"
            value={getFieldList(element, "technologies")}
            onChange={(e) =>
              updateField(
                "technologies",
                e.target.value
                  .split(",")
                  .map((s) => s.trim())
                  .filter(Boolean),
                `${element.id}-tech`
              )
            }
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
          />
        </label>
      </div>
    );
  }

  if (element.element_type === "education_item") {
    return (
      <div className="space-y-3 text-xs">
        <div className="grid grid-cols-2 gap-2">
          <label className="space-y-1">
            <span className="text-[11px] font-medium text-slate-700">Degree</span>
            <input
              type="text"
              value={getFieldStr(element, "degree")}
              onChange={(e) =>
                updateField("degree", e.target.value, `${element.id}-deg`)
              }
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] font-medium text-slate-700">
              Field of Study
            </span>
            <input
              type="text"
              value={getFieldStr(element, "field_of_study")}
              onChange={(e) =>
                updateField("field_of_study", e.target.value, `${element.id}-fos`)
              }
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">Institution</span>
            <input
              type="text"
              value={getFieldStr(element, "institution")}
              onChange={(e) =>
                updateField("institution", e.target.value, `${element.id}-inst`)
              }
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">Grade</span>
            <input
              type="text"
              value={getFieldStr(element, "grade")}
              onChange={(e) =>
                updateField("grade", e.target.value, `${element.id}-grade`)
              }
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">Start Date</span>
            <input
              type="text"
              value={getFieldStr(element, "start_date")}
              onChange={(e) =>
                updateField("start_date", e.target.value, `${element.id}-sd`)
              }
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">End Date</span>
            <input
              type="text"
              value={getFieldStr(element, "end_date")}
              onChange={(e) =>
                updateField("end_date", e.target.value || null, `${element.id}-ed`)
              }
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </label>
        </div>
      </div>
    );
  }

  if (element.element_type === "skill_group") {
    return (
      <div className="space-y-3 text-xs">
        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-slate-700">Category</span>
          <input
            type="text"
            value={element.content.label ?? ""}
            onChange={(e) =>
              updateContent({ label: e.target.value }, `${element.id}-label`)
            }
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
          />
        </label>
        <BulletsEditor
          label="Skills"
          items={element.content.items}
          onChange={(items, cKey) =>
            updateContent({ items }, cKey ? `${element.id}-${cKey}` : undefined)
          }
        />
      </div>
    );
  }

  if (element.element_type === "language_item") {
    return (
      <div className="grid grid-cols-2 gap-2 text-xs">
        <label className="space-y-1">
          <span className="text-[11px] font-medium text-slate-700">Language</span>
          <input
            type="text"
            value={getFieldStr(element, "language") || element.content.label || ""}
            onChange={(e) =>
              updateField("language", e.target.value, `${element.id}-lang`)
            }
            className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
          />
        </label>
        <label className="space-y-1">
          <span className="text-[11px] font-medium text-slate-700">Level</span>
          <input
            type="text"
            value={
              getFieldStr(element, "proficiency_level") ||
              element.content.text ||
              ""
            }
            onChange={(e) =>
              updateField("proficiency_level", e.target.value, `${element.id}-lvl`)
            }
            className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
          />
        </label>
      </div>
    );
  }

  if (element.element_type === "project_item") {
    return (
      <div className="space-y-3 text-xs">
        <div className="grid grid-cols-2 gap-2">
          <label className="space-y-1">
            <span className="text-[11px] font-medium text-slate-700">
              Project Name
            </span>
            <input
              type="text"
              value={getFieldStr(element, "name") || element.content.label || ""}
              onChange={(e) =>
                updateField("name", e.target.value, `${element.id}-pname`)
              }
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </label>
          <label className="space-y-1">
            <span className="text-[11px] text-slate-600">Role</span>
            <input
              type="text"
              value={getFieldStr(element, "role")}
              onChange={(e) =>
                updateField("role", e.target.value, `${element.id}-prole`)
              }
              className="w-full rounded-lg border border-slate-200 px-2 py-1.5 text-xs"
            />
          </label>
        </div>
        <label className="block space-y-1">
          <span className="text-[11px] font-medium text-slate-700">
            Description
          </span>
          <textarea
            rows={3}
            value={element.content.text ?? ""}
            onChange={(e) =>
              updateContent({ text: e.target.value }, `${element.id}-text`)
            }
            className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
          />
        </label>
        <BulletsEditor
          label="Achievements"
          items={element.content.items}
          onChange={(items, cKey) =>
            updateContent({ items }, cKey ? `${element.id}-${cKey}` : undefined)
          }
        />
      </div>
    );
  }

  // Fallback for key_value, certification_item, achievement_item, etc.
  return (
    <div className="space-y-3 text-xs">
      <label className="block space-y-1">
        <span className="text-[11px] font-medium text-slate-700">Label / Title</span>
        <input
          type="text"
          value={
            element.content.label ??
            getFieldStr(element, "name") ??
            getFieldStr(element, "title")
          }
          onChange={(e) => {
            const val = e.target.value;
            if (element.element_type === "certification_item") {
              updateField("name", val, `${element.id}-cname`);
            } else if (element.element_type === "achievement_item") {
              updateField("title", val, `${element.id}-atitle`);
            } else {
              updateContent({ label: val }, `${element.id}-label`);
            }
          }}
          className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
        />
      </label>
      <label className="block space-y-1">
        <span className="text-[11px] font-medium text-slate-700">
          Value / Details
        </span>
        <textarea
          rows={3}
          value={element.content.text ?? ""}
          onChange={(e) =>
            updateContent({ text: e.target.value }, `${element.id}-text`)
          }
          className="w-full rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs"
        />
      </label>
    </div>
  );
}
