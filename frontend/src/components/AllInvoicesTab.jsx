import { useEffect, useState, useCallback } from 'react'
import { listInvoices, deleteInvoice } from '../api.js'

export default function AllInvoicesTab({ refreshSignal }) {
  const [invoices, setInvoices] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  const load = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const data = await listInvoices()
      setInvoices(data)
    } catch (err) {
      setError(err.message || 'Could not load invoices.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load, refreshSignal])

  async function handleDelete(id) {
    if (!window.confirm('Delete this invoice? This cannot be undone.')) return
    try {
      await deleteInvoice(id)
      setInvoices((prev) => prev.filter((inv) => inv.id !== id))
    } catch (err) {
      setError(err.message || 'Delete failed.')
    }
  }

  return (
    <div className="panel">
      <div className="actions-row" style={{ marginTop: 0, marginBottom: 16 }}>
        <button className="secondary" onClick={load} disabled={loading}>
          🔄 Refresh list
        </button>
      </div>

      {error && <div className="banner danger" role="alert"><span>⚠️ {error}</span></div>}

      {invoices.length === 0 && !loading ? (
        <p style={{ color: 'var(--text-dim)' }}>No invoices processed yet.</p>
      ) : (
        <table className="invoices-table">
          <thead>
            <tr>
              <th>File</th>
              <th>Vendor</th>
              <th>Date</th>
              <th>Total</th>
              <th>Status</th>
              <th>Flags</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {invoices.map((inv) => (
              <tr key={inv.id}>
                <td>{inv.file_name}</td>
                <td>{inv.vendor_name || '—'}</td>
                <td>{inv.invoice_date_normalized || inv.invoice_date || '—'}</td>
                <td>{inv.total_amount != null ? `${inv.total_amount.toFixed(2)}` : '—'}</td>
                <td><span className={`badge ${inv.status}`}>{inv.status}</span></td>
                <td>
                  {inv.needs_review && <span title="Needs review">⚠️</span>}
                  {inv.is_duplicate && <span title="Possible duplicate"> 🔁</span>}
                </td>
                <td>
                  <button className="secondary" onClick={() => handleDelete(inv.id)} aria-label={`Delete ${inv.file_name}`}>
                    🗑️
                  </button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  )
}
