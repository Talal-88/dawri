import { useContext } from 'react';

import { type AuthState, AuthContext } from './AuthContext';

export function useAuth(): AuthState {
  const auth = useContext(AuthContext);
  if (auth === null) throw new Error('useAuth must be used inside <AuthProvider>');
  return auth;
}
