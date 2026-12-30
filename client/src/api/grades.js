import apiClient from './client';

/**
 * Bring one entry of the review queue into the shape the review page uses.
 */
const toReviewItem = (entry) => {
  const { grade } = entry;
  const limits = new Map(entry.criteria.map((c) => [String(c.id), c]));
  const criteria = grade.criteria_breakdown.map((c) => ({
    name: c.id,
    marks: c.awarded,
    max_marks: limits.get(c.id)?.marks ?? null,
    description: limits.get(c.id)?.description || '',
    justification: c.justification || '',
  }));
  // Do not repeat a justification that only lists the reasons of the criteria.
  const reasons = criteria.filter((c) => c.justification);
  const isRepeated = reasons.length > 0 && reasons.every((c) => grade.justification?.includes(c.justification));

  return {
    id: grade.id,
    question: entry.question_id,
    student_name: entry.student_name,
    marks: grade.awarded_marks,
    total_marks: grade.max_marks,
    criteria_marks: criteria,
    feedback: isRepeated ? '' : grade.justification,
    confidence_score: grade.confidence_score,
    ocr_confidence: entry.ocr_confidence,
    plagiarism_flag: grade.plagiarism_flag,
    similar_students: entry.similar_students,
    answer_images: entry.image_url ? [entry.image_url] : [],
    ocr_text: entry.extracted_text,
    text_corrected: entry.text_corrected,
  };
};

/**
 * Grade API endpoints - Used by TAs for review and approval
 */
export const gradesAPI = {
  /**
   * Get pending grades queue for TA review
   * priority: 'high', 'medium', 'low' or null for all
   */
  getQueue: async (examId, priority = null, limit = 500, offset = 0) => {
    const response = await apiClient.get('/api/grades/queue', {
      params: { exam_id: examId, priority, limit, offset },
    });
    return response.data.map(toReviewItem);
  },

  /**
   * Get grade by ID
   */
  getGrade: async (gradeId) => {
    const response = await apiClient.get(`/api/grades/${gradeId}`);
    return response.data;
  },

  /**
   * Get exam grading statistics
   */
  getExamStats: async (examId) => {
    const response = await apiClient.get(`/api/grades/${examId}/stats`);
    return response.data;
  },

  /**
   * Approve a grade. marks: what the TA saw, refused if it has changed since.
   */
  approveGrade: async (gradeId, marks, feedback = null) => {
    const response = await apiClient.patch(`/api/grades/${gradeId}/approve`, {
      feedback,
      awarded_marks: marks,
    });
    return response.data;
  },

  /**
   * Correct the OCR text and let the AI grade the answer again
   */
  regrade: async (gradeId, text) => {
    const response = await apiClient.post(
      `/api/grades/${gradeId}/regrade`,
      { extracted_text: text },
      { timeout: 0 } // waits while the free LLM limit is reached; the server gives up by itself
    );
    return toReviewItem(response.data);
  },

  /**
   * Override a grade (TA changes the score)
   * criteriaMarks: [{ name, marks, justification }]
   */
  overrideGrade: async (gradeId, criteriaMarks, reason) => {
    const response = await apiClient.patch(`/api/grades/${gradeId}/override`, {
      criteria_breakdown: criteriaMarks.map((c) => ({
        id: c.name,
        awarded: c.marks,
        justification: c.justification,
      })),
      reason,
    });
    return response.data;
  },

  /**
   * Get grades for an answer region
   */
  getGradesByAnswerRegion: async (answerRegionId) => {
    const response = await apiClient.get(`/api/grades/answer-region/${answerRegionId}`);
    return response.data;
  },
};

export default gradesAPI;
