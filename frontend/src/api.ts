const BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000';
import { getAccessToken, refreshAccessToken } from './supabase';

export async function api<T = any>(path: string, init: RequestInit = {}): Promise<T> {
  const request = (token: string | null) => {
    const headers = new Headers(init.headers);
    headers.set('Content-Type', 'application/json');
    if (token) headers.set('Authorization', `Bearer ${token}`);
    return fetch(`${BASE}/api${path}`, { ...init, headers });
  };
  let token = await getAccessToken();
  let response = await request(token);
  if (response.status === 401 && token) {
    token = await refreshAccessToken();
    response = await request(token);
  }
  if (!response.ok) {
    let message = `Request failed (${response.status})`;
    try { const body = await response.json(); message = body.detail || message; } catch { /* use status message */ }
    throw new Error(message);
  }
  if (response.status === 204) return undefined as T;
  return response.json();
}
