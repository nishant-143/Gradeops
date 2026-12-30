import { useEffect, useState, useCallback, useRef } from 'react'
import { useGradeStore } from '../store/gradeStore'
import { gradesAPI } from '../api'
import { errorMessage } from '../utils/errors'
import { useToast } from './useToast'

/**
 * Hook for managing the TA grading queue
 * Handles fetching, navigation, and updates
 */
export const useGradeQueue = (examId) => {
  const toast = useToast()
  const [isLoading, setIsLoading] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const savingRef = useRef(false)

  const gradeQueue = useGradeStore(s => s.gradeQueue)
  const currentGrade = useGradeStore(s => s.currentGrade)
  const currentIndex = useGradeStore(s => s.currentIndex)
  const setGradeQueue = useGradeStore(s => s.setGradeQueue)
  const setStats = useGradeStore(s => s.setStats)
  const nextGrade = useGradeStore(s => s.nextGrade)
  const previousGrade = useGradeStore(s => s.previousGrade)
  const markReviewed = useGradeStore(s => s.markReviewed)
  const replaceInQueue = useGradeStore(s => s.replaceInQueue)

  // Load the queue whenever another exam is chosen
  useEffect(() => {
    let isCurrent = true
    const loadQueue = async () => {
      setGradeQueue([])
      setStats({})
      if (!examId) return
      setIsLoading(true)
      try {
        const [queue, stats] = await Promise.all([
          gradesAPI.getQueue(examId),
          gradesAPI.getExamStats(examId),
        ])
        if (!isCurrent) return
        setGradeQueue(queue)
        setStats(stats)
      } catch (error) {
        if (isCurrent) toast.error(errorMessage(error, 'Failed to load grading queue'))
      } finally {
        if (isCurrent) setIsLoading(false)
      }
    }
    loadQueue()
    return () => { isCurrent = false }
  }, [examId, setGradeQueue, setStats, toast])

  // Returns true when saved. Ignores a second click while the first is on its way.
  const save = useCallback(async (request, onSaved, failureText) => {
    if (!currentGrade || savingRef.current) return false
    savingRef.current = true
    setIsSaving(true)
    try {
      onSaved(await request(currentGrade.id))
      return true
    } catch (error) {
      toast.error(errorMessage(error, failureText))
      return false
    } finally {
      savingRef.current = false
      setIsSaving(false)
    }
  }, [currentGrade, toast])

  const approve = useCallback(
    (feedback) => save(
      (id) => gradesAPI.approveGrade(id, currentGrade.marks, feedback?.trim() || null),
      (grade) => { markReviewed(grade.id, 'approved'); toast.success('Grade approved!') },
      'Failed to approve grade'
    ),
    [save, currentGrade, markReviewed, toast]
  )

  const override = useCallback(
    (criteriaMarks, reason) => save(
      (id) => gradesAPI.overrideGrade(id, criteriaMarks, reason),
      (grade) => { markReviewed(grade.id, 'overridden'); toast.success('Grade overridden!') },
      'Failed to override grade'
    ),
    [save, markReviewed, toast]
  )

  const regrade = useCallback(
    (text) => save(
      (id) => gradesAPI.regrade(id, text),
      (item) => {
        replaceInQueue(item)
        toast.success(`${item.student_name}, ${item.question}: graded again, ${currentGrade.marks} → ${item.marks} of ${item.total_marks} marks`)
      },
      'Failed to grade the answer again'
    ),
    [save, currentGrade, replaceInQueue, toast]
  )

  return {
    gradeQueue,
    currentGrade,
    currentIndex,
    isLoading,
    isSaving,
    nextGrade,
    previousGrade,
    approve,
    override,
    regrade,
    hasNext: currentIndex < gradeQueue.length - 1,
    hasPrev: currentIndex > 0,
    progress: `${currentIndex + 1} / ${gradeQueue.length}`,
  }
}

export default useGradeQueue
