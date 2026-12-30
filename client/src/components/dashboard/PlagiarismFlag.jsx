import React from 'react'
import { ShieldAlert } from 'lucide-react'

function PlagiarismFlag({ grade }) {
  if (!grade?.plagiarism_flag) return null

  const names = grade.similar_students || []

  return (
    <div style={{
      padding: '14px 16px',
      borderRadius: 12,
      background: 'rgba(239,68,68,0.08)',
      border: '1px solid rgba(239,68,68,0.2)',
    }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <ShieldAlert size={16} color="#ef4444" />
        <p style={{ fontSize: 13, fontWeight: 700, color: '#ef4444' }}>Possible Plagiarism</p>
      </div>
      <p style={{ fontSize: 12, color: '#ef4444', marginTop: 8, opacity: 0.8, lineHeight: 1.5 }}>
        This answer is very similar to another student&apos;s answer to the same question.
        Compare them before approving.
      </p>
      {names.length > 0 && (
        <p style={{ fontSize: 12, color: '#94a3b8', marginTop: 6 }}>
          Similar to: {names.join(', ')}
        </p>
      )}
    </div>
  )
}

export default React.memo(PlagiarismFlag)
