import { useEffect, useState } from "react";
import { fetchAuthenticatedBlobUrl } from "../api/client";

interface AuthenticatedAssetMediaProps {
  kind: "image" | "iframe";
  assetPath: string;
  cacheKey?: string;
  alt: string;
  className?: string;
}

export function AuthenticatedAssetMedia({
  kind,
  assetPath,
  cacheKey,
  alt,
  className,
}: AuthenticatedAssetMediaProps) {
  const [blobUrl, setBlobUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    let createdUrl: string | null = null;
    const controller = new AbortController();
    setFailed(false);

    const separator = assetPath.includes("?") ? "&" : "?";
    const pathWithBust = cacheKey
      ? `${assetPath}${separator}t=${encodeURIComponent(cacheKey)}`
      : assetPath;

    void fetchAuthenticatedBlobUrl(pathWithBust, controller.signal)
      .then((url) => {
        if (!active) {
          URL.revokeObjectURL(url);
          return;
        }
        createdUrl = url;
        setBlobUrl(url);
      })
      .catch(() => {
        if (active && !controller.signal.aborted) {
          setFailed(true);
        }
      });

    return () => {
      active = false;
      controller.abort();
      if (createdUrl) {
        URL.revokeObjectURL(createdUrl);
      }
    };
  }, [assetPath, cacheKey]);

  if (failed) {
    return (
      <div className="flex h-full w-full items-center justify-center p-4 text-xs text-slate-400">
        Unable to load preview
      </div>
    );
  }

  if (!blobUrl) {
    return (
      <div className="flex h-full w-full items-center justify-center p-4 text-xs text-slate-400">
        Loading...
      </div>
    );
  }

  if (kind === "iframe") {
    return <iframe title={alt} src={blobUrl} className={className} />;
  }

  return <img src={blobUrl} alt={alt} className={className} />;
}
