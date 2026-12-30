import React, { useState, useEffect } from 'react'
import {
  CheckCircle, Edit3, ChevronRight, ChevronLeft, FileText,
} from 'lucide-react'
import PlagiarismFlag from './PlagiarismFlag'
import GradeBreakdown from './GradeBreakdown'
import AnswerImagePane from './AnswerImagePane'
import { useToast } from '../../hooks'

function ReviewCard({ grade, onApprove, onOverride, onRegrade, onNext, onPrevious, hasNext, hasPrev, progress, isSaving, shortcutsEnabled }) {
  const toast = useToast()
  const [feedback, setFeedback] = useState('')
  const [isOverriding, setIsOverriding] = useState(false)
  const [overrideMarks, setOverrideMarks] = useState({}) // criterion name -> text of its input
  const [overrideReason, setOverrideReason] = useState('')

  const criteria = grade?.criteria_marks || []

  const startOverride = () => {
    setOverrideMarks(Object.fromEntries(criteria.map(c => [c.name, String(c.marks)])))
    setIsOverriding(true)
  }

  /* Enter approves (with the typed feedback), O opens the override form */
  useEffect(() => {
    const handler = (e) => {
      if (!grade || !shortcutsEnabled || isOverriding || isSaving || e.repeat) return
      if (['INPUT', 'TEXTAREA', 'SELECT', 'BUTTON'].includes(e.target.tagName)) return
      if (e.ctrlKey || e.metaKey || e.altKey) return
      if (e.key === 'Enter') { e.preventDefault(); onApprove(feedback) }
      if (e.key === 'o' || e.key === 'O') { e.preventDefault(); startOverride() }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  })

  if (!grade) {
    return (
      <div style={{
        padding: '48px 32px', textAlign: 'center',
        background: 'rgba(255,255,255,0.02)',
        border: '1px solid rgba(255,255,255,0.06)',
        borderRadius: 16,
      }}>
        <FileText size={40} color="#1e293b" style={{ margin: '0 auto 12px', display: 'block' }} />
        <p style={{ color: '#475569' }}>No submission selected</p>
      </div>
    )
  }

  const handleOverride = () => {
    const newMarks = criteria.map(c => ({ ...c, marks: Number(overrideMarks[c.name] || NaN) }))
    const wrong = newMarks.find(c =>
      !Number.isInteger(c.marks) || c.marks < 0 || (c.max_marks !== null && c.marks > c.max_marks)
    )
    if (wrong) {
      toast.error(`${wrong.name}: enter a whole number from 0 to ${wrong.max_marks ?? grade.total_marks}`)
      return
    }
    if (!overrideReason.trim()) {
      toast.error('Please give a reason for the override')
      return
    }
    onOverride(newMarks, overrideReason.trim())
  }

  const newTotal = criteria.reduce((sum, c) => sum + (parseInt(overrideMarks[c.name]) || 0), 0)

  /* Confidence radial */
  const confidence = grade.confidence_score ?? null
  const confPct = confidence !== null ? Math.round(confidence * 100) : null
  const confColor = confPct >= 80 ? '#10b981' : confPct >= 60 ? '#f59e0b' : '#ef4444'

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20, animation: 'slideUp 0.3s ease forwards' }}>

      {/* ── Top bar: student info + progress ── */}
      <div style={{
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        flexWrap: 'wrap', gap: 12,
        padding: '14px 20px',
        background: 'rgba(255,255,255,0.03)',
        border: '1px solid rgba(255,255,255,0.07)',
        borderRadius: 12,
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          {/* Student avatar */}
          <div style={{
            width: 38, height: 38, borderRadius: '50%',
            background: 'linear-gradient(135deg,#6366f1,#8b5cf6)',
            display: 'flex', alignItems: 'center', justifyContent: 'center',
            fontSize: 15, fontWeight: 700, color: '#fff',
          }}>
            {(grade.student_name || 'S')[0].toUpperCase()}
          </div>
          <div>
            <p style={{ fontSize: 14, fontWeight: 600, color: '#e2e8f0' }}>
              {grade.student_name || 'Unknown Student'}
            </p>
            <p style={{ fontSize: 12, color: '#475569' }}>{grade.question}</p>
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 20 }}>
          {/* Confidence indicator */}
          {confPct !== null && (
            <div style={{ textAlign: 'center' }}>
              <div style={{ position: 'relative', width: 44, height: 44, margin: '0 auto' }}>
                <svg width="44" height="44" style={{ transform: 'rotate(-90deg)' }}>
                  <circle cx="22" cy="22" r="18" fill="none" stroke="rgba(255,255,255,0.07)" strokeWidth="4" />
                  <circle cx="22" cy="22" r="18" fill="none" stroke={confColor} strokeWidth="4"
                    strokeDasharray={`${2 * Math.PI * 18}`}
                    strokeDashoffset={`${2 * Math.PI * 18 * (1 - confidence)}`}
                    strokeLinecap="round"
                    style={{ transition: 'stroke-dashoffset 0.5s ease' }}
                  />
                </svg>
                <span style={{
                  position: 'absolute', inset: 0,
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  fontSize: 11, fontWeight: 700, color: confColor,
                }}>
                  {confPct}%
                </span>
              </div>
              <p style={{ fontSize: 10, color: '#475569', marginTop: 3, fontWeight: 600 }}>AI Conf.</p>
            </div>
          )}

          {/* Progress */}
          <div style={{ textAlign: 'right' }}>
            <p style={{ fontSize: 13, fontWeight: 700, color: '#818cf8' }}>{progress}</p>
            <p style={{ fontSize: 11, color: '#475569' }}>in queue</p>
          </div>
        </div>
      </div>

      {/* ── Main split panel ── */}
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 340px', gap: 20, alignItems: 'start' }}>

        {/* Left: Answer image pane */}
        <AnswerImagePane grade={grade} onRegrade={onRegrade} isSaving={isSaving} />

        {/* Right column */}
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>

          {/* AI Grade breakdown */}
          <GradeBreakdown grade={grade} />

          {/* Plagiarism flag */}
          {grade.plagiarism_flag && <PlagiarismFlag grade={grade} />}

          {/* ── Actions panel ── */}
          <div style={{
            padding: 20,
            background: 'rgba(255,255,255,0.03)',
            border: '1px solid rgba(255,255,255,0.07)',
            borderRadius: 14,
          }}>
            {!isOverriding ? (
              <>
                <p style={{ fontSize: 12, fontWeight: 700, color: '#475569', letterSpacing: '0.06em', textTransform: 'uppercase', marginBottom: 12 }}>
                  TA Decision
                </p>

                {/* Feedback input */}
                <div style={{ marginBottom: 12 }}>
                  <label className="label">Feedback for Student <span style={{ color: '#334155', fontWeight: 400 }}>(optional)</span></label>
                  <textarea
                    className="input textarea"
                    value={feedback}
                    onChange={e => setFeedback(e.target.value)}
                    placeholder="Add feedback or comments for the student…"
                    rows={3}
                  />
                </div>

                {/* Approve button */}
                <button
                  onClick={() => onApprove(feedback)}
                  disabled={isSaving}
                  className="btn btn-success btn-full"
                  style={{ marginBottom: 8 }}
                >
                  <CheckCircle size={17} />
                  Approve Grade
                  <span style={{
                    marginLeft: 'auto', padding: '2px 7px', borderRadius: 5,
                    background: 'rgba(255,255,255,0.15)',
                    fontSize: 11, fontWeight: 700, letterSpacing: '0.04em',
                  }}>Enter</span>
                </button>

                {/* Override button */}
                <button
                  onClick={startOverride}
                  disabled={isSaving || criteria.length === 0}
                  className="btn btn-warning btn-full"
                >
                  <Edit3 size={17} />
                  Override Grade
                  <span style={{
                    marginLeft: 'auto', padding: '2px 7px', borderRadius: 5,
                    background: 'rgba(0,0,0,0.12)',
                    fontSize: 11, fontWeight: 700, letterSpacing: '0.04em',
                  }}>O</span>
                </button>
              </>
            ) : (
              <>
                <p style={{ fontSize: 12, fontWeight: 700, color: '#fcd34d', letterSpacing: '0.06em', textTransform: 'uppercase', marginBottom: 12 }}>
                  ✏️ Override Grade
                </p>

                {criteria.map(c => (
                  <div key={c.name} style={{ marginBottom: 12 }}>
                    <label className="label" htmlFor={`marks-${c.name}`}>
                      {c.name}{c.max_marks !== null && ` (max ${c.max_marks})`}
                    </label>
                    <input
                      id={`marks-${c.name}`}
                      type="number"
                      className="input"
                      value={overrideMarks[c.name] ?? ''}
                      onChange={e => setOverrideMarks(marks => ({ ...marks, [c.name]: e.target.value }))}
                      min="0"
                      max={c.max_marks ?? undefined}
                      step="1"
                    />
                  </div>
                ))}
                <p style={{ fontSize: 13, color: '#94a3b8', marginBottom: 12 }}>
                  New total: <strong>{newTotal} / {grade.total_marks}</strong>
                </p>

                <div style={{ marginBottom: 14 }}>
                  <label className="label">Reason for Override *</label>
                  <textarea
                    className="input textarea"
                    value={overrideReason}
                    onChange={e => setOverrideReason(e.target.value)}
                    placeholder="Explain why you're changing the AI grade…"
                    rows={3}
                    maxLength={1900}
                  />
                </div>

                <button onClick={handleOverride} disabled={isSaving} className="btn btn-warning btn-full" style={{ marginBottom: 8 }}>
                  Confirm Override
                </button>
                <button
                  onClick={() => { setIsOverriding(false); setOverrideReason('') }}
                  className="btn btn-ghost btn-full"
                >
                  Cancel
                </button>
              </>
            )}
          </div>

          {/* ── Navigation ── */}
          <div style={{ display: 'flex', gap: 10 }}>
            <button
              onClick={onPrevious}
              disabled={!hasPrev}
              className="btn btn-ghost"
              style={{ flex: 1 }}
            >
              <ChevronLeft size={16} />
              Previous
              <span style={{ marginLeft: 'auto', fontSize: 11, padding: '1px 6px', borderRadius: 4, background: 'rgba(255,255,255,0.08)' }}>K</span>
            </button>
            <button
              onClick={onNext}
              disabled={!hasNext}
              className="btn btn-primary"
              style={{ flex: 1 }}
            >
              Next
              <ChevronRight size={16} />
              <span style={{ marginLeft: 'auto', fontSize: 11, padding: '1px 6px', borderRadius: 4, background: 'rgba(255,255,255,0.15)' }}>J</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default ReviewCard
