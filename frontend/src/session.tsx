import { onIdTokenChanged, type User } from 'firebase/auth';
import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { auth } from './firebase';
import { api, type Identity } from './api';

const Session = createContext<User | undefined>(undefined);

export function useStudent() {
  const user = useContext(Session);
  if (!user) throw new Error('A signed-in student is required.');
  return user;
}

export function useData<T>(path: string) {
  const user = useStudent();
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{ path: string; data?: T; error?: string }>();
  useEffect(() => {
    const controller = new AbortController();
    api<T>(user, path, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setState({ path, data });
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) {
          setState({ path, error: error instanceof Error ? error.message : 'Could not load data.' });
        }
      });
    return () => controller.abort();
  }, [path, user, revision]);
  return {
    ...(state?.path === path ? state : undefined),
    retry: () => {
      setState(undefined);
      setRevision((value) => value + 1);
    },
  };
}

export function useIdentity() {
  return useData<Identity>('/me');
}

export function SessionGate({ signedOut, signedIn }: {
  signedOut: ReactNode;
  signedIn: ReactNode;
}) {
  const [user, setUser] = useState<User | null | undefined>();
  useEffect(() => {
    if (!auth) return;
    return onIdTokenChanged(auth, setUser);
  }, []);
  if (!auth) return <main className="standalone"><h1>Firebase setup required</h1><p>Copy frontend/.env.example to frontend/.env and restart the dev server.</p></main>;
  if (user === undefined) return <main className="standalone" role="status">Checking your session…</main>;
  if (!user) return signedOut;
  return <Session.Provider key={user.uid} value={user}>{signedIn}</Session.Provider>;
}
