import { useState } from 'react'
import { login, setSessionToken } from '../api.js'

export default function LoginScreen({ onLoggedIn }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    setLoading(true)
    setError(null)
    try {
      const data = await login(username, password)
      setSessionToken(data.access_token)
      onLoggedIn({ username: data.username, role: data.role })
    } catch (err) {
      setError(err.message || 'Login failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="app" style={{ maxWidth: 380, paddingTop: 90 }}>
      <header className="app-header" style={{ marginBottom: 24 }}>
        <div className="brand-mark" aria-hidden="true">🫒</div>
        <div>
          <p className="eyebrow">Casalonga Alimentari S.r.l. · Milano</p>
          <h1 style={{ fontSize: '1.5rem' }}>Sign in</h1>
        </div>
      </header>

      <form className="panel" onSubmit={handleSubmit}>
        <div className="field" style={{ marginBottom: 16 }}>
          <label htmlFor="username">Username</label>
          <input id="username" value={username} onChange={(e) => setUsername(e.target.value)} autoFocus required />
        </div>
        <div className="field" style={{ marginBottom: 16 }}>
          <label htmlFor="password">Password</label>
          <input id="password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </div>

        {error && (
          <div className="banner danger" role="alert">
            <span>⚠️ {error}</span>
          </div>
        )}

        <button className="primary" type="submit" disabled={loading} style={{ width: '100%' }}>
          {loading ? 'Signing in…' : 'Sign in'}
        </button>
      </form>
    </div>
  )
}
