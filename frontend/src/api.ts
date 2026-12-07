import type { User } from 'firebase/auth';

export type Identity = { uid: string; email: string | null; admin: boolean };
export type Course = { id: string; code: string; title: string; description: string };
export type CourseDocument = { id: string; filename: string; status: string; page_count: number | null };
export type Question = {
  id: string;
  user_id: string;
  course_id: string;
  question: string;
  answer: string;
  timestamp: string;
  sources: { document_id: string; filename: string; page: number; citation?: number | null }[];
};

export async function api<T>(user: User, path: string, signal?: AbortSignal, options: RequestInit = {}): Promise<T> {
  const token = await user.getIdToken();
  const headers = new Headers(options.headers);
  headers.set('Authorization', `Bearer ${token}`);
  const response = await fetch(`/api${path}`, {
    ...options,
    headers,
    cache: 'no-store',
    signal,
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(typeof payload?.detail === 'string' ? payload.detail : 'The service is unavailable. Try again.');
  }
  return response.status === 204 ? undefined as T : response.json();
}
