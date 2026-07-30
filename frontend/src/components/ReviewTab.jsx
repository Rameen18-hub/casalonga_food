import { useState, useEffect } from 'react'
import { updateInvoice } from '../api.js'

function emptyLineItem() {
  return { description: '', quantity: '', unit_price: '', line_total: '' }
}

export default function ReviewTab({ invoice, onConfirmed }) {
  const [vendor, setVendor] = useState('')
  const [invoiceNumber, setInvoiceNumber] = useState('')
  const [invoiceDate, setInvoiceDate] = useState('')
  const [totalAmount, setTotalAmount] = useState(0)
  const [currency, setCurrency] = useState('EUR')
  const [lineItems, setLineItems] = useState([])
  const [override, setOverride] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState(null)
  const [saved, setSaved] = useState(false)

  useEffect(() => {
    if (!invoice) return
    setVendor(invoice.vendor_name || '')
    setInvoiceNumber(invoice.invoice_number || '')
    setInvoiceDate(invoice.invoice_date || '')
    setTotalAmount(invoice.total_amount ?? 0)
    setCurrency(invoice.currency || 'EUR')
    setLineItems(invoice.line_items?.length ? invoice.line_items : [emptyLineItem()])
    setOverride(false)
    setSaved(false)
    setError(null)
  }, [invoice])

  if (!invoice) {
    return <div className="panel">Upload and extract an invoice first.</div>
  }

  if (invoice.status === 'processing') {
    return (
      <div className="panel">
        <div className="banner warn" role="status">
          <span>⏳ OCR is still running on this invoice — this will update automatically.</span>
        </div>
      </div>
    )
  }

  if (invoice.status === 'failed') {
    return (
      <div className="panel">
        <div className="banner danger" role="alert">
          <span>❌ Extraction failed: {invoice.error_message || 'Unknown error'}</span>
        </div>
      </div>
    )
  }

  const flagged = invoice.needs_review || invoice.is_duplicate
  const confidence = invoice.confidence_score ?? 0
  const confidenceLevel = confidence >= 80 ? 'good' : confidence >= 50 ? 'warn' : 'danger'

  function updateLineItem(idx, field, value) {
    setLineItems((items) => items.map((it, i) => (i === idx ? { ...it, [field]: value } : it)))
  }

  function addLineItem() {
    setLineItems((items) => [...items, emptyLineItem()])
  }

  function removeLineItem(idx) {
    setLineItems((items) => items.filter((_, i) => i !== idx))
  }

  async function handleConfirm() {
    setSaving(true)
    setError(null)
    try {
      const payload = {
        vendor_name: vendor,
        invoice_number: invoiceNumber,
        invoice_date: invoiceDate,
        total_amount: Number(totalAmount) || 0,
        currency,
        line_items: lineItems.map((it) => ({
          description: it.description || null,
          quantity: it.quantity === '' ? null : Number(it.quantity),
          unit_price: it.unit_price === '' ? null : Number(it.unit_price),
          line_total: it.line_total === '' ? null : Number(it.line_total),
        })),
        override_review_flag: override,
      }
      const updated = await updateInvoice(invoice.id, payload)
      setSaved(true)
      onConfirmed(updated)
    } catch (err) {
      setError(err.message || 'Save failed.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="panel">
      <h2 style={{ marginTop: 0 }}>📄 {invoice.file_name}</h2>

      <div className={`banner ${confidenceLevel}`}>
        <span>
          {confidenceLevel === 'good' ? '🟢' : confidenceLevel === 'warn' ? '🟡' : '🔴'}{' '}
          OCR confidence: {confidence.toFixed(1)}% · Status: {invoice.status}
        </span>
      </div>

      {invoice.vendor_is_fallback && (
        <div className="banner warn" role="alert">
          <span>⚠️ Vendor name could not be matched to a known label and was guessed from the document text — please verify it carefully.</span>
        </div>
      )}

      {invoice.is_duplicate && (
        <div className="banner danger" role="alert">
          <span>⚠️ A confirmed invoice with this same vendor + invoice number already exists. This may be a duplicate entry.</span>
        </div>
      )}

      {invoice.needs_review && !invoice.is_duplicate && (
        <div className="banner warn" role="alert">
          <span>⚠️ This extraction is flagged for review (low confidence or missing fields). Check every field carefully before confirming.</span>
        </div>
      )}

      <div className="field-row">
        <div className="field">
          <label htmlFor="vendor">Vendor</label>
          <input id="vendor" value={vendor} onChange={(e) => setVendor(e.target.value)} />
        </div>
        <div className="field">
          <label htmlFor="invoice-number">Invoice Number</label>
          <input id="invoice-number" value={invoiceNumber} onChange={(e) => setInvoiceNumber(e.target.value)} />
        </div>
      </div>

      <div className="field-row">
        <div className="field">
          <label htmlFor="invoice-date">Invoice Date</label>
          <input id="invoice-date" value={invoiceDate} onChange={(e) => setInvoiceDate(e.target.value)} placeholder="dd/mm/yyyy" />
        </div>
        <div className="field-row" style={{ marginBottom: 0 }}>
          <div className="field">
            <label htmlFor="total-amount">Total Amount</label>
            <input id="total-amount" type="number" step="0.01" value={totalAmount} onChange={(e) => setTotalAmount(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="currency">Currency</label>
            <input id="currency" value={currency} onChange={(e) => setCurrency(e.target.value)} />
          </div>
        </div>
      </div>

      <h3>Line Items</h3>
      <table className="line-items-table">
        <thead>
          <tr>
            <th>Description</th>
            <th>Qty</th>
            <th>Unit Price</th>
            <th>Line Total</th>
            <th></th>
          </tr>
        </thead>
        <tbody>
          {lineItems.map((item, idx) => (
            <tr key={idx}>
              <td><input aria-label={`Line item ${idx + 1} description`} value={item.description || ''} onChange={(e) => updateLineItem(idx, 'description', e.target.value)} /></td>
              <td><input aria-label={`Line item ${idx + 1} quantity`} type="number" value={item.quantity ?? ''} onChange={(e) => updateLineItem(idx, 'quantity', e.target.value)} /></td>
              <td><input aria-label={`Line item ${idx + 1} unit price`} type="number" step="0.01" value={item.unit_price ?? ''} onChange={(e) => updateLineItem(idx, 'unit_price', e.target.value)} /></td>
              <td><input aria-label={`Line item ${idx + 1} line total`} type="number" step="0.01" value={item.line_total ?? ''} onChange={(e) => updateLineItem(idx, 'line_total', e.target.value)} /></td>
              <td><button className="secondary" onClick={() => removeLineItem(idx)} aria-label={`Remove line item ${idx + 1}`}>✕</button></td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="actions-row">
        <button className="secondary" onClick={addLineItem}>+ Add line item</button>
      </div>

      <details className="raw-text-details">
        <summary>🔍 Raw OCR Text (for debugging)</summary>
        <pre>{invoice.raw_ocr_text || '(empty)'}</pre>
      </details>

      {flagged && (
        <div className="checkbox-row" style={{ marginTop: 16 }}>
          <input
            type="checkbox"
            id="override"
            checked={override}
            onChange={(e) => setOverride(e.target.checked)}
          />
          <label htmlFor="override">
            I have checked the flagged fields above and confirm this data is correct
          </label>
        </div>
      )}

      {error && <div className="banner danger" role="alert"><span>⚠️ {error}</span></div>}
      {saved && <div className="banner good" role="status"><span>✅ Invoice confirmed and saved.</span></div>}

      <div className="actions-row">
        <button
          className="primary"
          onClick={handleConfirm}
          disabled={saving || (flagged && !override)}
        >
          {saving ? 'Saving…' : '✅ Confirm & Save'}
        </button>
      </div>
    </div>
  )
}
