import { Save, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { deleteVaultSingleton, saveVaultSingleton } from "../../api/careerVault";
import { ApiError, type FieldErrors } from "../../api/client";
import type {
  AdditionalInfo,
  AdditionalInfoPayload,
  PersonalInfo,
  PersonalInfoPayload,
  ProfessionalSummary,
  ProfessionalSummaryPayload,
} from "../../api/types";
import {
  isValidDateFormat,
  isValidEmail,
  isValidOptionalUrl,
  TagListInput,
  TextAreaInput,
  TextInput,
  type SaveIndicatorState,
} from "./FormFields";

interface SingletonFooterProps {
  hasRecord: boolean;
  isBusy: boolean;
  onDelete: () => Promise<void>;
  saveLabel: string;
}

function SingletonActions({
  hasRecord,
  isBusy,
  onDelete,
  saveLabel,
}: SingletonFooterProps) {
  const [confirmDelete, setConfirmDelete] = useState(false);

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-100 pt-4">
      <div>
        {hasRecord ? (
          confirmDelete ? (
            <div className="flex items-center gap-2">
              <span className="text-xs text-rose-700">Delete saved section?</span>
              <button
                type="button"
                disabled={isBusy}
                onClick={async () => {
                  await onDelete();
                  setConfirmDelete(false);
                }}
                className="rounded-lg bg-rose-600 px-2.5 py-1.5 text-xs font-medium text-white hover:bg-rose-700 disabled:opacity-60"
              >
                Confirm Delete
              </button>
              <button
                type="button"
                disabled={isBusy}
                onClick={() => setConfirmDelete(false)}
                className="rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-50"
              >
                Cancel
              </button>
            </div>
          ) : (
            <button
              type="button"
              disabled={isBusy}
              onClick={() => setConfirmDelete(true)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-600 hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700"
            >
              <Trash2 className="h-3.5 w-3.5" />
              <span>Clear Section</span>
            </button>
          )
        ) : (
          <span className="text-xs text-slate-400">
            Not yet saved in your Career Vault.
          </span>
        )}
      </div>

      <button
        type="submit"
        disabled={isBusy}
        className="inline-flex items-center gap-2 rounded-lg bg-slate-900 px-4 py-2 text-xs font-medium text-white transition-colors hover:bg-slate-800 disabled:opacity-60"
      >
        <Save className="h-3.5 w-3.5" />
        <span>{saveLabel}</span>
      </button>
    </div>
  );
}

// ------------------------------------------------------------------
// 1. Personal Information
// ------------------------------------------------------------------
const EMPTY_PERSONAL: PersonalInfoPayload = {
  first_name: "",
  last_name: "",
  professional_title: "",
  email: "",
  phone: "",
  street_address: "",
  postal_code: "",
  city: "",
  country: "",
  date_of_birth: "",
  nationality: "",
  linkedin_url: "",
  github_url: "",
  portfolio_url: "",
};

export function PersonalInfoEditor({
  value,
  onSaved,
  onDeleted,
  onStatusChange,
}: {
  value: PersonalInfo | null;
  onSaved: (record: PersonalInfo) => void;
  onDeleted: () => void;
  onStatusChange: (status: SaveIndicatorState, message?: string | null) => void;
}) {
  const [form, setForm] = useState<PersonalInfoPayload>(EMPTY_PERSONAL);
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [isBusy, setIsBusy] = useState(false);

  useEffect(() => {
    setForm(
      value
        ? {
            first_name: value.first_name,
            last_name: value.last_name,
            professional_title: value.professional_title,
            email: value.email,
            phone: value.phone,
            street_address: value.street_address,
            postal_code: value.postal_code,
            city: value.city,
            country: value.country,
            date_of_birth: value.date_of_birth,
            nationality: value.nationality,
            linkedin_url: value.linkedin_url,
            github_url: value.github_url,
            portfolio_url: value.portfolio_url,
          }
        : EMPTY_PERSONAL
    );
    setErrors({});
    setFormError(null);
  }, [value]);

  const updateField = <K extends keyof PersonalInfoPayload>(
    key: K,
    nextVal: PersonalInfoPayload[K]
  ) => {
    setForm((prev) => ({ ...prev, [key]: nextVal }));
    setErrors((prev) => ({ ...prev, [key]: "" }));
    setFormError(null);
    onStatusChange("dirty");
  };

  const validate = (): FieldErrors => {
    const next: FieldErrors = {};
    if (!form.first_name.trim()) next.first_name = "First name is required.";
    if (!form.last_name.trim()) next.last_name = "Last name is required.";
    if (!form.email.trim()) {
      next.email = "Email is required.";
    } else if (!isValidEmail(form.email)) {
      next.email = "Please enter a valid email address.";
    }
    if (form.date_of_birth.trim() && !isValidDateFormat(form.date_of_birth)) {
      next.date_of_birth = "Use YYYY-MM or YYYY-MM-DD format.";
    }
    if (!isValidOptionalUrl(form.linkedin_url)) {
      next.linkedin_url = "URL must start with http:// or https://.";
    }
    if (!isValidOptionalUrl(form.github_url)) {
      next.github_url = "URL must start with http:// or https://.";
    }
    if (!isValidOptionalUrl(form.portfolio_url)) {
      next.portfolio_url = "URL must start with http:// or https://.";
    }
    return next;
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const clientErrors = validate();
    if (Object.keys(clientErrors).length > 0) {
      setErrors(clientErrors);
      onStatusChange("error", "Please fix highlighted fields");
      return;
    }

    setIsBusy(true);
    setFormError(null);
    onStatusChange("saving");
    try {
      const saved = await saveVaultSingleton<PersonalInfoPayload, PersonalInfo>(
        "personal-info",
        form
      );
      onSaved(saved);
      onStatusChange("saved", "Personal info saved");
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors(err.fieldErrors);
        setFormError(err.message);
        onStatusChange("error", err.message);
      } else {
        setFormError("Unable to save personal information.");
        onStatusChange("error", "Save failed");
      }
    } finally {
      setIsBusy(false);
    }
  };

  const handleDelete = async () => {
    setIsBusy(true);
    onStatusChange("saving");
    try {
      await deleteVaultSingleton("personal-info");
      setForm(EMPTY_PERSONAL);
      onDeleted();
      onStatusChange("saved", "Personal info cleared");
    } catch (err) {
      const message = err instanceof Error ? err.message : "Delete failed";
      setFormError(message);
      onStatusChange("error", message);
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-6">
      {!value ? (
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-3 text-xs text-slate-600">
          Add your verified contact details and DACH/EU personal metadata. All fields
          remain local and independent of any specific resume.
        </div>
      ) : null}

      {formError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {formError}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <TextInput
          id="pi-first-name"
          label="First Name"
          required
          value={form.first_name}
          onChange={(v) => updateField("first_name", v)}
          error={errors.first_name}
          placeholder="Clara"
        />
        <TextInput
          id="pi-last-name"
          label="Last Name"
          required
          value={form.last_name}
          onChange={(v) => updateField("last_name", v)}
          error={errors.last_name}
          placeholder="Weber"
        />
        <TextInput
          id="pi-title"
          label="Professional Title"
          value={form.professional_title}
          onChange={(v) => updateField("professional_title", v)}
          placeholder="Senior Software Engineer"
        />
        <TextInput
          id="pi-email"
          label="Email Address"
          type="email"
          required
          value={form.email}
          onChange={(v) => updateField("email", v)}
          error={errors.email}
          placeholder="clara.weber@example.de"
        />
        <TextInput
          id="pi-phone"
          label="Phone Number"
          value={form.phone}
          onChange={(v) => updateField("phone", v)}
          placeholder="+49 170 1234567"
        />
        <TextInput
          id="pi-dob"
          label="Date of Birth"
          value={form.date_of_birth}
          onChange={(v) => updateField("date_of_birth", v)}
          error={errors.date_of_birth}
          hint="Optional (YYYY-MM-DD or YYYY-MM)"
          placeholder="1994-05-14"
        />
        <TextInput
          id="pi-street"
          label="Street Address"
          value={form.street_address}
          onChange={(v) => updateField("street_address", v)}
          placeholder="Musterstraße 12"
        />
        <div className="grid grid-cols-3 gap-3">
          <TextInput
            id="pi-postal"
            label="Postal Code"
            value={form.postal_code}
            onChange={(v) => updateField("postal_code", v)}
            placeholder="80331"
          />
          <div className="col-span-2">
            <TextInput
              id="pi-city"
              label="City"
              value={form.city}
              onChange={(v) => updateField("city", v)}
              placeholder="Munich"
            />
          </div>
        </div>
        <TextInput
          id="pi-country"
          label="Country"
          value={form.country}
          onChange={(v) => updateField("country", v)}
          placeholder="Germany"
        />
        <TextInput
          id="pi-nationality"
          label="Nationality"
          value={form.nationality}
          onChange={(v) => updateField("nationality", v)}
          placeholder="German"
        />
      </div>

      <div className="grid grid-cols-1 gap-4 border-t border-slate-100 pt-4 sm:grid-cols-3">
        <TextInput
          id="pi-linkedin"
          label="LinkedIn URL"
          type="url"
          value={form.linkedin_url}
          onChange={(v) => updateField("linkedin_url", v)}
          error={errors.linkedin_url}
          placeholder="https://linkedin.com/in/..."
        />
        <TextInput
          id="pi-github"
          label="GitHub URL"
          type="url"
          value={form.github_url}
          onChange={(v) => updateField("github_url", v)}
          error={errors.github_url}
          placeholder="https://github.com/..."
        />
        <TextInput
          id="pi-portfolio"
          label="Portfolio / Website"
          type="url"
          value={form.portfolio_url}
          onChange={(v) => updateField("portfolio_url", v)}
          error={errors.portfolio_url}
          placeholder="https://example.de"
        />
      </div>

      <SingletonActions
        hasRecord={Boolean(value)}
        isBusy={isBusy}
        onDelete={handleDelete}
        saveLabel={value ? "Update Personal Info" : "Save Personal Info"}
      />
    </form>
  );
}

// ------------------------------------------------------------------
// 2. Professional Summary
// ------------------------------------------------------------------
const EMPTY_SUMMARY: ProfessionalSummaryPayload = {
  headline: "",
  summary: "",
  years_of_experience: null,
  core_strengths: [],
};

export function ProfessionalSummaryEditor({
  value,
  onSaved,
  onDeleted,
  onStatusChange,
}: {
  value: ProfessionalSummary | null;
  onSaved: (record: ProfessionalSummary) => void;
  onDeleted: () => void;
  onStatusChange: (status: SaveIndicatorState, message?: string | null) => void;
}) {
  const [form, setForm] = useState<ProfessionalSummaryPayload>(EMPTY_SUMMARY);
  const [yearsText, setYearsText] = useState("");
  const [errors, setErrors] = useState<FieldErrors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [isBusy, setIsBusy] = useState(false);

  useEffect(() => {
    if (value) {
      setForm({
        headline: value.headline,
        summary: value.summary,
        years_of_experience: value.years_of_experience,
        core_strengths: value.core_strengths,
      });
      setYearsText(
        value.years_of_experience === null ? "" : String(value.years_of_experience)
      );
    } else {
      setForm(EMPTY_SUMMARY);
      setYearsText("");
    }
    setErrors({});
    setFormError(null);
  }, [value]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const nextErrors: FieldErrors = {};
    if (!form.summary.trim()) {
      nextErrors.summary = "Professional summary is required.";
    }
    let parsedYears: number | null = null;
    if (yearsText.trim()) {
      const n = Number(yearsText);
      if (!Number.isInteger(n) || n < 0 || n > 70) {
        nextErrors.years_of_experience = "Enter a whole number between 0 and 70.";
      } else {
        parsedYears = n;
      }
    }

    if (Object.keys(nextErrors).length > 0) {
      setErrors(nextErrors);
      onStatusChange("error", "Please fix highlighted fields");
      return;
    }

    setIsBusy(true);
    setFormError(null);
    onStatusChange("saving");
    try {
      const saved = await saveVaultSingleton<
        ProfessionalSummaryPayload,
        ProfessionalSummary
      >("professional-summary", {
        ...form,
        years_of_experience: parsedYears,
      });
      onSaved(saved);
      onStatusChange("saved", "Summary saved");
    } catch (err) {
      if (err instanceof ApiError) {
        setErrors(err.fieldErrors);
        setFormError(err.message);
        onStatusChange("error", err.message);
      } else {
        setFormError("Unable to save professional summary.");
        onStatusChange("error", "Save failed");
      }
    } finally {
      setIsBusy(false);
    }
  };

  const handleDelete = async () => {
    setIsBusy(true);
    onStatusChange("saving");
    try {
      await deleteVaultSingleton("professional-summary");
      setForm(EMPTY_SUMMARY);
      setYearsText("");
      onDeleted();
      onStatusChange("saved", "Summary cleared");
    } catch (err) {
      const message = err instanceof Error ? err.message : "Delete failed";
      setFormError(message);
      onStatusChange("error", message);
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      {!value ? (
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-3 text-xs text-slate-600">
          Write a concise, factual summary of your experience and domain focus.
        </div>
      ) : null}

      {formError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {formError}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
        <div className="sm:col-span-2">
          <TextInput
            id="ps-headline"
            label="Profile Headline"
            value={form.headline}
            onChange={(v) => {
              setForm((p) => ({ ...p, headline: v }));
              onStatusChange("dirty");
            }}
            placeholder="Backend & Distributed Systems Engineer"
          />
        </div>
        <TextInput
          id="ps-years"
          label="Years of Experience"
          type="number"
          value={yearsText}
          onChange={(v) => {
            setYearsText(v);
            setErrors((p) => ({ ...p, years_of_experience: "" }));
            onStatusChange("dirty");
          }}
          error={errors.years_of_experience}
          placeholder="8"
        />
      </div>

      <TextAreaInput
        id="ps-summary"
        label="Professional Summary"
        required
        rows={5}
        value={form.summary}
        onChange={(v) => {
          setForm((p) => ({ ...p, summary: v }));
          setErrors((p) => ({ ...p, summary: "" }));
          onStatusChange("dirty");
        }}
        error={errors.summary}
        placeholder="Summarize your core engineering/business background, domain expertise, and verified impact..."
      />

      <TagListInput
        id="ps-strengths"
        label="Core Strengths"
        items={form.core_strengths}
        onChange={(items) => {
          setForm((p) => ({ ...p, core_strengths: items }));
          onStatusChange("dirty");
        }}
        placeholder="e.g., API Architecture, Team Leadership"
        hint="Comma-separated or press Enter after each strength."
      />

      <SingletonActions
        hasRecord={Boolean(value)}
        isBusy={isBusy}
        onDelete={handleDelete}
        saveLabel={value ? "Update Summary" : "Save Summary"}
      />
    </form>
  );
}

// ------------------------------------------------------------------
// 3. Additional Information
// ------------------------------------------------------------------
const EMPTY_ADDITIONAL: AdditionalInfoPayload = {
  notice_period: "",
  work_authorization: "",
  relocation_willingness: "",
  driving_license: "",
  volunteering: "",
  interests: [],
  notes: "",
};

export function AdditionalInfoEditor({
  value,
  onSaved,
  onDeleted,
  onStatusChange,
}: {
  value: AdditionalInfo | null;
  onSaved: (record: AdditionalInfo) => void;
  onDeleted: () => void;
  onStatusChange: (status: SaveIndicatorState, message?: string | null) => void;
}) {
  const [form, setForm] = useState<AdditionalInfoPayload>(EMPTY_ADDITIONAL);
  const [formError, setFormError] = useState<string | null>(null);
  const [isBusy, setIsBusy] = useState(false);

  useEffect(() => {
    setForm(
      value
        ? {
            notice_period: value.notice_period,
            work_authorization: value.work_authorization,
            relocation_willingness: value.relocation_willingness,
            driving_license: value.driving_license,
            volunteering: value.volunteering,
            interests: value.interests,
            notes: value.notes,
          }
        : EMPTY_ADDITIONAL
    );
    setFormError(null);
  }, [value]);

  const updateField = <K extends keyof AdditionalInfoPayload>(
    key: K,
    nextVal: AdditionalInfoPayload[K]
  ) => {
    setForm((prev) => ({ ...prev, [key]: nextVal }));
    setFormError(null);
    onStatusChange("dirty");
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const hasAny = Boolean(
      form.notice_period.trim() ||
        form.work_authorization.trim() ||
        form.relocation_willingness.trim() ||
        form.driving_license.trim() ||
        form.volunteering.trim() ||
        form.interests.length > 0 ||
        form.notes.trim()
    );
    if (!hasAny) {
      const msg = "Provide at least one field before saving additional information.";
      setFormError(msg);
      onStatusChange("error", msg);
      return;
    }

    setIsBusy(true);
    setFormError(null);
    onStatusChange("saving");
    try {
      const saved = await saveVaultSingleton<AdditionalInfoPayload, AdditionalInfo>(
        "additional-info",
        form
      );
      onSaved(saved);
      onStatusChange("saved", "Additional info saved");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Save failed";
      setFormError(msg);
      onStatusChange("error", msg);
    } finally {
      setIsBusy(false);
    }
  };

  const handleDelete = async () => {
    setIsBusy(true);
    onStatusChange("saving");
    try {
      await deleteVaultSingleton("additional-info");
      setForm(EMPTY_ADDITIONAL);
      onDeleted();
      onStatusChange("saved", "Additional info cleared");
    } catch (err) {
      const msg = err instanceof Error ? err.message : "Delete failed";
      setFormError(msg);
      onStatusChange("error", msg);
    } finally {
      setIsBusy(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-5">
      {!value ? (
        <div className="rounded-lg border border-dashed border-slate-300 bg-slate-50 px-4 py-3 text-xs text-slate-600">
          Store German and European application essentials such as notice period
          (Kündigungsfrist), work permit status, volunteering, and personal interests.
        </div>
      ) : null}

      {formError ? (
        <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-xs text-rose-700">
          {formError}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
        <TextInput
          id="ai-notice"
          label="Notice Period / Availability"
          value={form.notice_period}
          onChange={(v) => updateField("notice_period", v)}
          placeholder="3 months to quarter end"
        />
        <TextInput
          id="ai-work-auth"
          label="Work Authorization / Visa"
          value={form.work_authorization}
          onChange={(v) => updateField("work_authorization", v)}
          placeholder="EU Citizen / German Permanent Residence"
        />
        <TextInput
          id="ai-relocation"
          label="Relocation / Remote Preference"
          value={form.relocation_willingness}
          onChange={(v) => updateField("relocation_willingness", v)}
          placeholder="Open to relocation within DACH"
        />
        <TextInput
          id="ai-license"
          label="Driving License"
          value={form.driving_license}
          onChange={(v) => updateField("driving_license", v)}
          placeholder="Class B"
        />
      </div>

      <TextAreaInput
        id="ai-volunteering"
        label="Volunteering & Community Involvement"
        rows={3}
        value={form.volunteering}
        onChange={(v) => updateField("volunteering", v)}
        placeholder="Mentor at local coding workshop, open-source contributor..."
      />

      <TagListInput
        id="ai-interests"
        label="Interests"
        items={form.interests}
        onChange={(items) => updateField("interests", items)}
        placeholder="e.g., Alpine hiking, Typography"
      />

      <TextAreaInput
        id="ai-notes"
        label="Additional Verified Notes"
        rows={3}
        value={form.notes}
        onChange={(v) => updateField("notes", v)}
        placeholder="Any other factual details relevant for applications..."
      />

      <SingletonActions
        hasRecord={Boolean(value)}
        isBusy={isBusy}
        onDelete={handleDelete}
        saveLabel={value ? "Update Additional Info" : "Save Additional Info"}
      />
    </form>
  );
}
