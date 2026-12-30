import React, { useRef, useState } from 'react'
import { Download, Loader2, Target, Upload } from 'lucide-react'
import { accuracyAPI } from '../../api'
import { useToast } from '../../hooks'
import { errorMessage } from '../../utils/errors'

const round = (value, digits = 0) => Number(value.toFixed(digits))
const cell = { padding: '8px 10px', textAlign: 'left', fontSize: 13, color: '#94a3b8' }
const head = { ...cell, fontSize: 11, fontWeight: 600, color: '#64748b', textTransform: 'uppercase' }

function describeBias(bias) {
  if (Math.abs(bias) < 0.05) return 'The AI is neither stricter nor more generous on average.'
  return `On average the AI gives ${round(Math.abs(bias), 1)} marks ${bias > 0 ? 'more' : 'less'} than the teacher.`
}

function Result({ result }) {
  const numbers = [
    { label: 'Same mark', value: `${round(result.exact_percent)}%` },
    { label: 'Within 1 mark', value: `${round(result.within_one_percent)}%` },
    { label: 'Average difference', value: `${round(result.average_error, 1)} marks` },
    { label: 'Of the maximum', value: `${round(result.average_error_percent)}%` },
  ]
  return (
    <div style={{ marginTop: 20 }}>
      <p style={{ fontSize: 13, color: '#94a3b8', marginBottom: 12 }}>
        Compared {result.answers} of {result.graded_answers} AI-graded answers. {describeBias(result.bias)}
      </p>
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(130px, 1fr))', gap: 10 }}>
        {numbers.map(n => (
          <div key={n.label} style={{ padding: '12px 14px', borderRadius: 10, background: 'rgba(255,255,255,0.03)', border: '1px solid rgba(255,255,255,0.07)' }}>
            <p style={{ fontSize: 12, color: '#64748b' }}>{n.label}</p>
            <p style={{ fontSize: 20, fontWeight: 700, color: '#e2e8f0', marginTop: 2 }}>{n.value}</p>
          </div>
        ))}
      </div>
      {result.small_sample && (
        <p style={{ fontSize: 13, color: '#fcd34d', marginTop: 12 }}>
          This is a small sample, so the numbers can change a lot. Mark at least 30 answers before relying on them.
        </p>
      )}
      {result.corrected_texts > 0 && (
        <p style={{ fontSize: 13, color: '#94a3b8', marginTop: 8 }}>
          In {result.corrected_texts} of these answers a TA corrected the OCR text before the AI graded it again.
        </p>
      )}

      <div style={{ overflowX: 'auto', marginTop: 16 }}>
        <table style={{ width: '100%', borderCollapse: 'collapse' }}>
          <thead>
            <tr>{['Question', 'Answers', 'Same mark', 'Within 1', 'Avg. difference'].map(h => <th key={h} style={head}>{h}</th>)}</tr>
          </thead>
          <tbody>
            {result.questions.map(q => (
              <tr key={q.question} style={{ borderTop: '1px solid rgba(255,255,255,0.06)' }}>
                <td style={{ ...cell, color: '#e2e8f0' }}>{q.question}</td>
                <td style={cell}>{q.answers}</td>
                <td style={cell}>{round(q.exact_percent)}%</td>
                <td style={cell}>{round(q.within_one_percent)}%</td>
                <td style={cell}>{round(q.average_error, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {result.largest_differences.length > 0 && (
        <>
          <p style={{ fontSize: 13, fontWeight: 600, color: '#e2e8f0', margin: '16px 0 6px' }}>Largest differences</p>
          {result.largest_differences.map((d, i) => (
            <p key={i} style={{ fontSize: 13, color: '#94a3b8', padding: '4px 0' }}>
              {d.student_name}, {d.question}: AI {d.ai_marks}, teacher {d.teacher_marks} (of {d.max_marks})
            </p>
          ))}
        </>
      )}
    </div>
  )
}

/**
 * AccuracyCheck: a teacher marks the same answers without seeing the AI's
 * marks, then both are compared.
 */
export default function AccuracyCheck({ examId }) {
  const toast = useToast()
  const fileInputRef = useRef(null)
  const [busy, setBusy] = useState(null) // 'download' | 'compare'
  const [result, setResult] = useState(null)

  const download = async () => {
    setBusy('download')
    try {
      const url = URL.createObjectURL(await accuracyAPI.downloadSheet(examId))
      const a = document.createElement('a')
      a.href = url; a.download = `marking_sheet_${examId}.csv`
      document.body.appendChild(a); a.click()
      document.body.removeChild(a); URL.revokeObjectURL(url)
    } catch (error) {
      // The body is a blob here, so it cannot be shown as text
      toast.error(error.response?.status === 404
        ? 'The AI has not graded any answer yet'
        : errorMessage(error, 'Failed to download the marking sheet'))
    } finally { setBusy(null) }
  }

  const compare = async (file) => {
    if (!file) return
    setBusy('compare')
    setResult(null)
    try {
      setResult(await accuracyAPI.compare(examId, file))
    } catch (error) {
      toast.error(errorMessage(error, 'Failed to compare the marks'), { duration: 10000 })
    } finally { setBusy(null) }
  }

  const icon = (name, Icon) => busy === name
    ? <Loader2 size={15} style={{ animation: 'spinSlow 0.8s linear infinite' }} />
    : <Icon size={15} />

  return (
    <div className="glass-card" style={{ padding: 24 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
        <Target size={16} color="#818cf8" />
        <h3 style={{ fontSize: 15, fontWeight: 700, color: '#e2e8f0' }}>Check the AI&apos;s Accuracy</h3>
      </div>
      <p style={{ fontSize: 13, color: '#94a3b8', lineHeight: 1.6, marginBottom: 16 }}>
        Download the marking sheet and let a teacher fill in the teacher_marks column from the original papers.
        The sheet leaves out the AI&apos;s marks so they don&apos;t influence the teacher. Then upload it here.
      </p>
      <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
        <button onClick={download} disabled={busy !== null} className="btn btn-ghost">
          {icon('download', Download)} Download Marking Sheet
        </button>
        <button onClick={() => fileInputRef.current?.click()} disabled={busy !== null} className="btn btn-primary">
          {icon('compare', Upload)} Upload Filled Sheet
        </button>
        <input
          ref={fileInputRef}
          type="file"
          accept=".csv"
          aria-label="Filled marking sheet"
          onChange={e => { compare(e.target.files[0]); e.target.value = '' }}
          style={{ display: 'none' }}
        />
      </div>
      {result && <Result result={result} />}
    </div>
  )
}
