import { useState, type FormEvent } from 'react'
import { api, type Role, type User } from '../api'
import { useAuth } from '../auth'

export default function Login() {
  const { signIn } = useAuth()
  const [mode, setMode] = useState<'login' | 'register'>('login')
  const [email, setEmail] = useState('')
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [role, setRole] = useState<Role>('student')
  const [inviteCode, setInviteCode] = useState('')
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)

  async function submit(e: FormEvent) {
    e.preventDefault()
    setError('')
    setBusy(true)
    try {
      const body = mode === 'login' ? { email, password } : { email, password, name, role, invite_code: role === 'teacher' ? inviteCode : '' }
      const res = await api.post<{ token: string; user: User }>(`/auth/${mode}`, body)
      signIn(res.token, res.user)
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="login">
      <h1>HWCAI</h1>
      <p className="muted">Submit work, get it checked, answer a few questions, get your grade.</p>
      <form className="card stack" onSubmit={submit}>
        <h2>{mode === 'login' ? 'Sign in' : 'Create an account'}</h2>
        {mode === 'register' && (
          <>
            <label>Full name<input value={name} onChange={(e) => setName(e.target.value)} required /></label>
            <label>
              I am a
              <select value={role} onChange={(e) => setRole(e.target.value as Role)}>
                <option value="student">Student</option>
                <option value="teacher">Teacher</option>
              </select>
            </label>
            {role === 'teacher' && (
              <label>Teacher invite code<input value={inviteCode} onChange={(e) => setInviteCode(e.target.value)} required /></label>
            )}
          </>
        )}
        <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
        <label>Password<input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={6} /></label>
        {error && <p className="error">{error}</p>}
        <button disabled={busy}>{mode === 'login' ? 'Sign in' : 'Create account'}</button>
        <button type="button" className="link" onClick={() => setMode(mode === 'login' ? 'register' : 'login')}>
          {mode === 'login' ? 'New here? Create an account' : 'Already have an account? Sign in'}
        </button>
      </form>
    </div>
  )
}
