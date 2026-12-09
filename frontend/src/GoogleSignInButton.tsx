import { useState } from 'react';
import { supabase } from './supabase';

export default function GoogleSignInButton() {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function signIn() {
    if (!supabase) {
      setError('Supabase sign-in is not configured.');
      return;
    }

    setBusy(true);
    setError('');
    try {
      const { error: authError } = await supabase.auth.signInWithOAuth({
        provider: 'google',
        options: { redirectTo: `${window.location.origin}/app` },
      });
      if (authError) throw authError;
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : 'Google sign-in failed.');
      setBusy(false);
    }
  }

  return (
    <>
      <button
        className="btn btn-outline"
        type="button"
        onClick={signIn}
        disabled={busy}
        style={{ width: '100%', justifyContent: 'center', marginBottom: 12 }}
      >
        <span aria-hidden="true" style={{ fontWeight: 700, marginRight: 8 }}>
          G
        </span>
        {busy ? 'Connecting to Google...' : 'Continue with Google'}
      </button>
      {error && (
        <p role="alert" style={{ color: '#b42318', fontSize: 13, margin: '0 0 12px' }}>
          {error}
        </p>
      )}
    </>
  );
}
