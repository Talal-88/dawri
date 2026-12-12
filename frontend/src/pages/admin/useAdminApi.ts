import { useMemo } from 'react';

import { createAdminApi } from '../../api/admin';
import { useAuth } from '../../auth/useAuth';

export function useAdminApi() {
  const { token, handleUnauthorized } = useAuth();
  return useMemo(
    () => createAdminApi(token ?? '', handleUnauthorized),
    [token, handleUnauthorized],
  );
}
