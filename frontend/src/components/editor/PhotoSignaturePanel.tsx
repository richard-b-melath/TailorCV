import { useCallback, useEffect, useState } from "react";
import { Image as ImageIcon, PenTool, RefreshCw, Trash2, Upload } from "lucide-react";
import { assetFileUrl, listAssets, uploadAsset } from "../../api/assets";
import type { AssetRead, PhotoCropConfig, TemplateLayoutOptions } from "../../api/types";

interface PhotoSignaturePanelProps<T extends TemplateLayoutOptions> {
  value: T;
  onChange: (updater: (prev: T) => T, coalesceKey?: string) => void;
  onNavigateToAssets?: () => void;
}

const DEFAULT_CROP: PhotoCropConfig = {
  zoom: 1,
  offset_x_pct: 0,
  offset_y_pct: 0,
};

export function PhotoSignaturePanel<T extends TemplateLayoutOptions>({
  value,
  onChange,
  onNavigateToAssets,
}: PhotoSignaturePanelProps<T>) {
  const [photoAssets, setPhotoAssets] = useState<AssetRead[]>([]);
  const [signatureAssets, setSignatureAssets] = useState<AssetRead[]>([]);
  const [isLoadingAssets, setIsLoadingAssets] = useState(false);
  const [isUploadingPhoto, setIsUploadingPhoto] = useState(false);
  const [isUploadingSig, setIsUploadingSig] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const loadAssets = useCallback(async () => {
    setIsLoadingAssets(true);
    try {
      const [photosRes, extraRes, sigsRes] = await Promise.all([
        listAssets({ category: "profile_photo" }),
        listAssets({ category: "additional_image" }),
        listAssets({ category: "signature" }),
      ]);
      setPhotoAssets([...photosRes.items, ...extraRes.items]);
      setSignatureAssets(sigsRes.items);
    } catch {
      // Leave empty if backend unavailable
    } finally {
      setIsLoadingAssets(false);
    }
  }, []);

  useEffect(() => {
    void loadAssets();
  }, [loadAssets]);

  const crop = value.photo_crop ?? DEFAULT_CROP;
  const activePhotoSrc = value.photo_asset_id
    ? assetFileUrl(value.photo_asset_id)
    : value.photo_data_url;
  const activeSignatureSrc = value.signature_asset_id
    ? assetFileUrl(value.signature_asset_id)
    : value.signature_data_url;

  const handlePhotoUpload = async (file: File) => {
    setIsUploadingPhoto(true);
    setUploadError(null);
    try {
      const created = await uploadAsset({
        file,
        category: "profile_photo",
      });
      await loadAssets();
      onChange((prev) => ({
        ...prev,
        photo_enabled: true,
        photo_asset_id: created.id,
        photo_data_url: "",
        photo_crop: DEFAULT_CROP,
      }));
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Failed to upload photograph.");
    } finally {
      setIsUploadingPhoto(false);
    }
  };

  const handleSignatureUpload = async (file: File) => {
    setIsUploadingSig(true);
    setUploadError(null);
    try {
      const created = await uploadAsset({
        file,
        category: "signature",
      });
      await loadAssets();
      onChange((prev) => ({
        ...prev,
        signature_enabled: true,
        signature_asset_id: created.id,
        signature_data_url: "",
      }));
    } catch (err) {
      setUploadError(err instanceof Error ? err.message : "Failed to upload signature.");
    } finally {
      setIsUploadingSig(false);
    }
  };

  const updateCrop = (patch: Partial<PhotoCropConfig>, coalesceKey: string) => {
    onChange(
      (prev) => ({
        ...prev,
        photo_crop: {
          ...(prev.photo_crop ?? DEFAULT_CROP),
          ...patch,
        },
      }),
      coalesceKey
    );
  };

  return (
    <div className="space-y-4 text-xs">
      <div className="flex items-center justify-between gap-2">
        <p className="font-semibold text-slate-800">Photograph & Signature</p>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => void loadAssets()}
            disabled={isLoadingAssets}
            title="Refresh Asset Library items"
            className="inline-flex items-center gap-1 rounded border border-slate-200 px-2 py-0.5 text-[11px] text-slate-600 hover:bg-slate-50"
          >
            <RefreshCw className={`h-3 w-3 ${isLoadingAssets ? "animate-spin" : ""}`} />
            Sync
          </button>
          {onNavigateToAssets ? (
            <button
              type="button"
              onClick={onNavigateToAssets}
              className="text-[11px] font-medium text-slate-700 underline hover:text-slate-900"
            >
              Asset Library
            </button>
          ) : null}
        </div>
      </div>

      {uploadError ? (
        <div className="rounded-md border border-red-200 bg-red-50 px-2.5 py-1.5 text-[11px] text-red-700">
          {uploadError}
        </div>
      ) : null}

      {/* Photograph Section */}
      <div className="space-y-2.5 rounded-lg border border-slate-200 bg-slate-50/70 p-3">
        <div className="flex items-center justify-between">
          <label className="flex items-center gap-2 font-medium text-slate-800">
            <input
              type="checkbox"
              checked={value.photo_enabled}
              onChange={(e) =>
                onChange((prev) => ({ ...prev, photo_enabled: e.target.checked }))
              }
            />
            <ImageIcon className="h-3.5 w-3.5 text-slate-500" />
            <span>Include Photograph (Optional)</span>
          </label>
          {value.photo_enabled || activePhotoSrc ? (
            <button
              type="button"
              onClick={() =>
                onChange((prev) => ({
                  ...prev,
                  photo_enabled: false,
                  photo_asset_id: null,
                  photo_data_url: "",
                  photo_crop: DEFAULT_CROP,
                }))
              }
              className="inline-flex items-center gap-1 rounded border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-red-600 hover:bg-red-50"
            >
              <Trash2 className="h-3 w-3" />
              Remove
            </button>
          ) : null}
        </div>

        {value.photo_enabled ? (
          <div className="space-y-2.5 pt-1">
            {!activePhotoSrc ? (
              <p className="rounded border border-dashed border-slate-300 bg-white px-2.5 py-2 text-[11px] text-slate-500">
                No photograph selected. Upload a photo or choose one from your Asset Library (no
                placeholder photo will be inserted).
              </p>
            ) : (
              <div className="flex items-center gap-3 rounded-md border border-slate-200 bg-white p-2">
                <div
                  className="shrink-0 overflow-hidden border border-slate-300 bg-slate-100"
                  style={{
                    width: `${Math.max(36, Math.min(72, value.photo_width_mm * 1.4))}px`,
                    height: `${Math.max(36, Math.min(92, value.photo_height_mm * 1.4))}px`,
                    borderRadius: `${Math.min(36, value.photo_border_radius_mm * 1.4)}px`,
                  }}
                >
                  <img
                    src={activePhotoSrc}
                    alt="Selected portrait preview"
                    className="h-full w-full object-cover"
                    style={{
                      transform: `translate(${crop.offset_x_pct}%, ${crop.offset_y_pct}%) scale(${crop.zoom})`,
                      transformOrigin: "center center",
                    }}
                  />
                </div>
                <div className="min-w-0 flex-1 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-medium text-slate-700">
                      Crop & Framing Preview
                    </span>
                    <button
                      type="button"
                      onClick={() => updateCrop(DEFAULT_CROP, "photo-crop-reset")}
                      className="text-[11px] text-slate-500 underline hover:text-slate-800"
                    >
                      Reset Crop
                    </button>
                  </div>
                  <label className="block">
                    <div className="flex justify-between text-[10px] text-slate-500">
                      <span>Zoom</span>
                      <span>{crop.zoom.toFixed(2)}x</span>
                    </div>
                    <input
                      type="range"
                      min={1}
                      max={3}
                      step={0.05}
                      value={crop.zoom}
                      onChange={(e) =>
                        updateCrop({ zoom: Number(e.target.value) }, "photo-crop-zoom")
                      }
                      className="w-full"
                    />
                  </label>
                  <div className="grid grid-cols-2 gap-2">
                    <label className="block">
                      <div className="flex justify-between text-[10px] text-slate-500">
                        <span>Pan X</span>
                        <span>{crop.offset_x_pct.toFixed(0)}%</span>
                      </div>
                      <input
                        type="range"
                        min={-50}
                        max={50}
                        step={1}
                        value={crop.offset_x_pct}
                        onChange={(e) =>
                          updateCrop(
                            { offset_x_pct: Number(e.target.value) },
                            "photo-crop-x"
                          )
                        }
                        className="w-full"
                      />
                    </label>
                    <label className="block">
                      <div className="flex justify-between text-[10px] text-slate-500">
                        <span>Pan Y</span>
                        <span>{crop.offset_y_pct.toFixed(0)}%</span>
                      </div>
                      <input
                        type="range"
                        min={-50}
                        max={50}
                        step={1}
                        value={crop.offset_y_pct}
                        onChange={(e) =>
                          updateCrop(
                            { offset_y_pct: Number(e.target.value) },
                            "photo-crop-y"
                          )
                        }
                        className="w-full"
                      />
                    </label>
                  </div>
                </div>
              </div>
            )}

            <div className="grid grid-cols-2 gap-2">
              <label className="block space-y-1">
                <span className="text-[11px] text-slate-600">Select from Asset Library</span>
                <select
                  value={value.photo_asset_id ?? ""}
                  onChange={(e) => {
                    const selectedId = e.target.value || null;
                    onChange((prev) => ({
                      ...prev,
                      photo_asset_id: selectedId,
                      photo_data_url: selectedId ? "" : prev.photo_data_url,
                    }));
                  }}
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                >
                  <option value="">-- Choose saved photo --</option>
                  {photoAssets.map((asset) => (
                    <option key={asset.id} value={asset.id}>
                      {asset.name}
                    </option>
                  ))}
                </select>
              </label>

              <div className="space-y-1">
                <span className="block text-[11px] text-slate-600">Upload New Photo</span>
                <label className="flex cursor-pointer items-center justify-center gap-1.5 rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50">
                  <Upload className="h-3.5 w-3.5" />
                  <span>{isUploadingPhoto ? "Uploading..." : "Upload PNG/JPG"}</span>
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    disabled={isUploadingPhoto}
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      e.target.value = "";
                      if (file) void handlePhotoUpload(file);
                    }}
                    className="hidden"
                  />
                </label>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="block space-y-0.5">
                <span className="text-[11px] text-slate-600">Position</span>
                <select
                  value={value.photo_position}
                  onChange={(e) =>
                    onChange((prev) => ({
                      ...prev,
                      photo_position: e.target.value as "top-right" | "top-left",
                    }))
                  }
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                >
                  <option value="top-right">Top Right</option>
                  <option value="top-left">Top Left</option>
                </select>
              </label>
              <label className="block space-y-0.5">
                <span className="text-[11px] text-slate-600">Vertical Alignment</span>
                <select
                  value={value.photo_alignment}
                  onChange={(e) =>
                    onChange((prev) => ({
                      ...prev,
                      photo_alignment: e.target.value as "start" | "center" | "end",
                    }))
                  }
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                >
                  <option value="start">Top</option>
                  <option value="center">Center</option>
                  <option value="end">Bottom</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-3 gap-2">
              <label className="block space-y-0.5">
                <span className="text-[11px] text-slate-600">Width (mm)</span>
                <input
                  type="number"
                  min={15}
                  max={60}
                  step={1}
                  value={value.photo_width_mm}
                  onChange={(e) =>
                    onChange(
                      (prev) => ({
                        ...prev,
                        photo_width_mm: Math.max(15, Math.min(60, Number(e.target.value) || 34)),
                      }),
                      "photo-w"
                    )
                  }
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                />
              </label>
              <label className="block space-y-0.5">
                <span className="text-[11px] text-slate-600">Height (mm)</span>
                <input
                  type="number"
                  min={15}
                  max={75}
                  step={1}
                  value={value.photo_height_mm}
                  onChange={(e) =>
                    onChange(
                      (prev) => ({
                        ...prev,
                        photo_height_mm: Math.max(15, Math.min(75, Number(e.target.value) || 44)),
                      }),
                      "photo-h"
                    )
                  }
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                />
              </label>
              <label className="block space-y-0.5">
                <span className="text-[11px] text-slate-600">Radius (mm)</span>
                <input
                  type="number"
                  min={0}
                  max={30}
                  step={0.5}
                  value={value.photo_border_radius_mm}
                  onChange={(e) =>
                    onChange(
                      (prev) => ({
                        ...prev,
                        photo_border_radius_mm: Math.max(
                          0,
                          Math.min(30, Number(e.target.value) || 0)
                        ),
                      }),
                      "photo-rad"
                    )
                  }
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                />
              </label>
            </div>
          </div>
        ) : null}
      </div>

      {/* Signature Section */}
      <div className="space-y-2.5 rounded-lg border border-slate-200 bg-slate-50/70 p-3">
        <div className="flex items-center justify-between">
          <label className="flex items-center gap-2 font-medium text-slate-800">
            <input
              type="checkbox"
              checked={value.signature_enabled}
              onChange={(e) =>
                onChange((prev) => ({ ...prev, signature_enabled: e.target.checked }))
              }
            />
            <PenTool className="h-3.5 w-3.5 text-slate-500" />
            <span>Include Signature (Optional)</span>
          </label>
          {value.signature_enabled && activeSignatureSrc ? (
            <button
              type="button"
              onClick={() =>
                onChange((prev) => ({
                  ...prev,
                  signature_asset_id: null,
                  signature_data_url: "",
                }))
              }
              className="rounded border border-slate-200 bg-white px-2 py-0.5 text-[11px] text-slate-600 hover:bg-slate-100"
            >
              Clear Image
            </button>
          ) : null}
        </div>

        {value.signature_enabled ? (
          <div className="space-y-2.5 pt-1">
            {activeSignatureSrc ? (
              <div
                className="flex items-center justify-center rounded border border-slate-200 p-2"
                style={{
                  backgroundImage:
                    "linear-gradient(45deg, #f1f5f9 25%, transparent 25%), linear-gradient(-45deg, #f1f5f9 25%, transparent 25%), linear-gradient(45deg, transparent 75%, #f1f5f9 75%), linear-gradient(-45deg, transparent 75%, #f1f5f9 75%)",
                  backgroundSize: "12px 12px",
                  backgroundPosition: "0 0, 0 6px, 6px -6px, -6px 0",
                }}
              >
                <img
                  src={activeSignatureSrc}
                  alt="Signature preview"
                  className="max-h-12 max-w-[160px] object-contain"
                />
              </div>
            ) : null}

            <div className="grid grid-cols-2 gap-2">
              <label className="block space-y-1">
                <span className="text-[11px] text-slate-600">Select Saved Signature</span>
                <select
                  value={value.signature_asset_id ?? ""}
                  onChange={(e) => {
                    const selectedId = e.target.value || null;
                    onChange((prev) => ({
                      ...prev,
                      signature_asset_id: selectedId,
                      signature_data_url: selectedId ? "" : prev.signature_data_url,
                    }));
                  }}
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                >
                  <option value="">-- Choose saved signature --</option>
                  {signatureAssets.map((asset) => (
                    <option key={asset.id} value={asset.id}>
                      {asset.name}
                    </option>
                  ))}
                </select>
              </label>

              <div className="space-y-1">
                <span className="block text-[11px] text-slate-600">
                  Upload Signature (Transparent PNG)
                </span>
                <label className="flex cursor-pointer items-center justify-center gap-1.5 rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50">
                  <Upload className="h-3.5 w-3.5" />
                  <span>{isUploadingSig ? "Uploading..." : "Upload PNG"}</span>
                  <input
                    type="file"
                    accept="image/png,image/jpeg,image/webp"
                    disabled={isUploadingSig}
                    onChange={(e) => {
                      const file = e.target.files?.[0];
                      e.target.value = "";
                      if (file) void handleSignatureUpload(file);
                    }}
                    className="hidden"
                  />
                </label>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2">
              <input
                type="text"
                placeholder="Location (optional, e.g., München)"
                value={value.signature_place}
                onChange={(e) =>
                  onChange(
                    (prev) => ({ ...prev, signature_place: e.target.value }),
                    "sig-place"
                  )
                }
                className="rounded border border-slate-200 bg-white px-2 py-1 text-xs"
              />
              <input
                type="text"
                placeholder="Date (optional)"
                value={value.signature_date}
                onChange={(e) =>
                  onChange(
                    (prev) => ({ ...prev, signature_date: e.target.value }),
                    "sig-date"
                  )
                }
                className="rounded border border-slate-200 bg-white px-2 py-1 text-xs"
              />
              <input
                type="text"
                placeholder="Typed name below signature (optional)"
                value={value.signature_name}
                onChange={(e) =>
                  onChange(
                    (prev) => ({ ...prev, signature_name: e.target.value }),
                    "sig-name"
                  )
                }
                className="col-span-2 rounded border border-slate-200 bg-white px-2 py-1 text-xs"
              />
            </div>

            <div className="grid grid-cols-2 gap-2">
              <label className="block space-y-0.5">
                <span className="text-[11px] text-slate-600">Position</span>
                <select
                  value={value.signature_position}
                  onChange={(e) =>
                    onChange((prev) => ({
                      ...prev,
                      signature_position: e.target.value as
                        | "bottom-right"
                        | "bottom-left"
                        | "inline",
                    }))
                  }
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                >
                  <option value="bottom-right">Bottom Right</option>
                  <option value="bottom-left">Bottom Left</option>
                  <option value="inline">Inline</option>
                </select>
              </label>
              <label className="block space-y-0.5">
                <span className="text-[11px] text-slate-600">Alignment</span>
                <select
                  value={value.signature_alignment}
                  onChange={(e) =>
                    onChange((prev) => ({
                      ...prev,
                      signature_alignment: e.target.value as "left" | "center" | "right",
                    }))
                  }
                  className="w-full rounded border border-slate-200 bg-white px-2 py-1 text-xs"
                >
                  <option value="left">Left</option>
                  <option value="center">Center</option>
                  <option value="right">Right</option>
                </select>
              </label>
            </div>

            <div className="grid grid-cols-4 gap-2">
              <label className="block space-y-0.5">
                <span className="text-[10px] text-slate-600">Width (mm)</span>
                <input
                  type="number"
                  min={15}
                  max={120}
                  step={1}
                  value={value.signature_width_mm}
                  onChange={(e) =>
                    onChange(
                      (prev) => ({
                        ...prev,
                        signature_width_mm: Math.max(
                          15,
                          Math.min(120, Number(e.target.value) || 45)
                        ),
                      }),
                      "sig-w"
                    )
                  }
                  className="w-full rounded border border-slate-200 bg-white px-1.5 py-1 text-xs"
                />
              </label>
              <label className="block space-y-0.5">
                <span className="text-[10px] text-slate-600">Height (mm)</span>
                <input
                  type="number"
                  min={5}
                  max={45}
                  step={1}
                  value={value.signature_height_mm}
                  onChange={(e) =>
                    onChange(
                      (prev) => ({
                        ...prev,
                        signature_height_mm: Math.max(
                          5,
                          Math.min(45, Number(e.target.value) || 14)
                        ),
                      }),
                      "sig-h"
                    )
                  }
                  className="w-full rounded border border-slate-200 bg-white px-1.5 py-1 text-xs"
                />
              </label>
              <label className="block space-y-0.5">
                <span className="text-[10px] text-slate-600">Before (mm)</span>
                <input
                  type="number"
                  min={0}
                  max={40}
                  step={1}
                  value={value.signature_spacing_before_mm}
                  onChange={(e) =>
                    onChange(
                      (prev) => ({
                        ...prev,
                        signature_spacing_before_mm: Math.max(
                          0,
                          Math.min(40, Number(e.target.value) || 0)
                        ),
                      }),
                      "sig-before"
                    )
                  }
                  className="w-full rounded border border-slate-200 bg-white px-1.5 py-1 text-xs"
                />
              </label>
              <label className="block space-y-0.5">
                <span className="text-[10px] text-slate-600">After (mm)</span>
                <input
                  type="number"
                  min={0}
                  max={40}
                  step={1}
                  value={value.signature_spacing_after_mm}
                  onChange={(e) =>
                    onChange(
                      (prev) => ({
                        ...prev,
                        signature_spacing_after_mm: Math.max(
                          0,
                          Math.min(40, Number(e.target.value) || 0)
                        ),
                      }),
                      "sig-after"
                    )
                  }
                  className="w-full rounded border border-slate-200 bg-white px-1.5 py-1 text-xs"
                />
              </label>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}
