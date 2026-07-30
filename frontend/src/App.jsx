import { useState, useRef, useEffect, useCallback } from 'react'
import UploadTab from './components/UploadTab.jsx'
import ReviewTab from './components/ReviewTab.jsx'
import AllInvoicesTab from './components/AllInvoicesTab.jsx'
import LoginScreen from './components/LoginScreen.jsx'
import { getInvoice, clearSessionToken } from './api.js'

const TABS = [
  { id: 'upload', label: '📤 Upload' },
  { id: 'review', label: '✅ Review & Confirm' },
  { id: 'all', label: '📋 All Invoices' },
]

export default function App() {
  const [user, setUser] = useState(null)
  const [activeTab, setActiveTab] = useState('upload')
  const [currentInvoice, setCurrentInvoice] = useState(null)
  const [refreshSignal, setRefreshSignal] = useState(0)
  const pollRef = useRef(null)

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current)
      pollRef.current = null
    }
  }, [])

  // Extraction runs in the background on the server (see backend
  // routers/invoices.py) — poll until it leaves "processing" so the UI
  // never shows a stale result from an earlier upload while waiting.
  const pollUntilDone = useCallback((invoiceId) => {
    stopPolling()
    pollRef.current = setInterval(async () => {
      try {
        const updated = await getInvoice(invoiceId)
        setCurrentInvoice(updated)
        if (updated.status !== 'processing') {
          stopPolling()
          setRefreshSignal((n) => n + 1)
        }
      } catch (_err) {
        stopPolling()
      }
    }, 1500)
  }, [stopPolling])

  useEffect(() => () => stopPolling(), [stopPolling])

  function handleExtracted(invoice) {
    setCurrentInvoice(invoice)
    setActiveTab('review')
    if (invoice.status === 'processing') {
      pollUntilDone(invoice.id)
    }
  }

  function handleConfirmed(invoice) {
    setCurrentInvoice(invoice)
    setRefreshSignal((n) => n + 1)
  }

  function handleLogout() {
    clearSessionToken()
    setUser(null)
    setCurrentInvoice(null)
    setActiveTab('upload')
  }

  if (!user) {
    return <LoginScreen onLoggedIn={setUser} />
  }

  return (
    <div className="app">
      <header className="app-header">
        <div className="brand-mark" aria-hidden="true">🫒</div>
        <div style={{ flex: 1 }}>
          <p className="eyebrow">Casalonga Alimentari S.r.l. · Milano</p>
          <h1>Invoice Data Extraction</h1>
          <p className="subtitle">Upload a supplier invoice to auto-extract vendor, amount, date, and line items.</p>
        </div>
        <div style={{ textAlign: 'right' }}>
          <p style={{ margin: '0 0 6px', fontSize: '0.85rem', color: 'var(--text-dim)' }}>
            Signed in as <strong>{user.username}</strong>
          </p>
          <button className="secondary" onClick={handleLogout}>Sign out</button>
        </div>
      </header>

      <nav className="tabs" role="tablist" aria-label="Invoice workflow">
        {TABS.map((tab) => (
          <button
            key={tab.id}
            role="tab"
            aria-selected={activeTab === tab.id}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </nav>

      {activeTab === 'upload' && <UploadTab onExtracted={handleExtracted} />}
      {activeTab === 'review' && <ReviewTab invoice={currentInvoice} onConfirmed={handleConfirmed} />}
      {activeTab === 'all' && <AllInvoicesTab refreshSignal={refreshSignal} />}
    </div>
  )
}
