import { useEffect, useState } from 'react';

import type { AdminApi } from '../../api/admin';

/** Object URL of the branch QR code (the image needs the auth header, so no plain <img src>). */
export function useQrUrl(api: AdminApi, branchId: number, slug: string): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    let objectUrl: string | null = null;
    let cancelled = false;
    api
      .qrBlob(branchId)
      .then((blob) => {
        if (cancelled) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => setUrl(null));
    return () => {
      cancelled = true;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
    // The slug is part of the encoded link: reload the image when it changes.
  }, [api, branchId, slug]);
  return url;
}
