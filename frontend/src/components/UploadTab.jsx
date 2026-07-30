import { useRef, useState } from 'react'
import { extractInvoice } from '../api.js'

const ALLOWED_TYPES = ['.pdf', '.png', '.jpg', '.jpeg', '.tiff', '.bmp']

export default function UploadTab({ onExtracted }) {
  const [file, setFile] = useState(null)
  const [dragOver, setDragOver] = useState(false)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)
  const inputRef = useRef(null)

  function pickFile(f) {
    setError(null)
    setFile(f)
  }

  function handleDrop(e) {
    e.preventDefault()
    setDragOver(false)
    if (e.dataTransfer.files?.[0]) pickFile(e.dataTransfer.files[0])
  }

  async function handleRun() {
    if (!file) return
    setLoading(true)
    setError(null)
    try {
      const invoice = await extractInvoice(file)
      onExtracted(invoice)
      setFile(null)
      if (inputRef.current) inputRef.current.value = ''
    } catch (err) {
      setError(err.message || 'Extraction failed.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="panel">
      <div
        className={`dropzone${dragOver ? ' dragover' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
        onDragLeave={() => setDragOver(false)}
        onDrop={handleDrop}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        aria-label="Upload an invoice file"
        onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') inputRef.current?.click() }}
      >
        <input
          ref={inputRef}
          type="file"
          accept={ALLOWED_TYPES.join(',')}
          onChange={(e) => e.target.files?.[0] && pickFile(e.target.files[0])}
        />
        {file ? (
          <p>📄 {file.name}</p>
        ) : (
          <p>Drop an invoice here (PDF, PNG, JPG) or click to browse</p>
        )}
      </div>

      {error && (
        <div className="banner danger" role="alert">
          <span>⚠️ {error}</span>
        </div>
      )}

      <div className="actions-row">
        <button className="primary" disabled={!file || loading} onClick={handleRun}>
          {loading ? 'Running OCR…' : 'Run Extraction'}
        </button>
        {file && !loading && (
          <button className="secondary" onClick={() => { setFile(null); if (inputRef.current) inputRef.current.value = '' }}>
            Clear
          </button>
        )}
      </div>
    </div>
  )
}
