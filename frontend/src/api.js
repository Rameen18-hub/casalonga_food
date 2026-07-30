const API_URL = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const API_KEY = import.meta.env.VITE_API_KEY || ''

let sessionToken = null

// Per-user login token, held in memory only (never localStorage — a page
// refresh requires logging in again). Falls back to the legacy shared
// API_KEY if no one has logged in yet, so existing setups keep working.
export function setSessionToken(token) {
  sessionToken = token
}

export function clearSessionToken() {
  sessionToken = null
}

function authHeaders(extra = {}) {
  if (sessionToken) return { ...extra, Authorization: `Bearer ${sessionToken}` }
  if (API_KEY) return { ...extra, 'X-API-Key': API_KEY }
  return extra
}

async function handle(res) {
  if (!res.ok) {
    let detail = res.statusText
    try {
      const data = await res.json()
      detail = data.detail || detail
    } catch (_) {}
    const err = new Error(detail)
    err.status = res.status
    throw err
  }
  if (res.status === 204) return null
  return res.json()
}

export async function login(username, password) {
  const res = await fetch(`${API_URL}/api/auth/login`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ username, password }),
  })
  return handle(res)
}

export async function extractInvoice(file) {
  const formData = new FormData()
  formData.append('file', file)
  const res = await fetch(`${API_URL}/api/invoices/extract`, {
    method: 'POST',
    headers: authHeaders(),
    body: formData,
  })
  return handle(res)
}

export async function listInvoices() {
  const res = await fetch(`${API_URL}/api/invoices`, { headers: authHeaders() })
  return handle(res)
}

export async function getInvoice(id) {
  const res = await fetch(`${API_URL}/api/invoices/${id}`, { headers: authHeaders() })
  return handle(res)
}

export async function updateInvoice(id, payload) {
  const res = await fetch(`${API_URL}/api/invoices/${id}`, {
    method: 'PUT',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(payload),
  })
  return handle(res)
}

export async function deleteInvoice(id) {
  const res = await fetch(`${API_URL}/api/invoices/${id}`, {
    method: 'DELETE',
    headers: authHeaders(),
  })
  return handle(res)
}
