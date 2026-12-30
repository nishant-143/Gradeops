import apiClient from './client';

/**
 * Exam API endpoints
 */
export const examsAPI = {
  /**
   * List all exams for current user
   */
  listExams: async (limit = 500, offset = 0) => {
    // The server returns only their own exams to instructors, and all to TAs
    const params = { limit, offset };
    const response = await apiClient.get('/api/exams', { params });
    return response.data;
  },

  /**
   * Get exam by ID
   */
  getExam: async (examId) => {
    const response = await apiClient.get(`/api/exams/${examId}`);
    return response.data;
  },

  /**
   * Create new exam
   */
  createExam: async (title, description = '') => {
    const response = await apiClient.post('/api/exams', {
      title: title.trim(),
      description: description.trim() || null,
    });
    return response.data;
  },

  /**
   * Update exam
   */
  updateExam: async (examId, updates) => {
    const response = await apiClient.put(`/api/exams/${examId}`, updates);
    return response.data;
  },

  /**
   * Delete exam
   */
  deleteExam: async (examId) => {
    const response = await apiClient.delete(`/api/exams/${examId}`);
    return response.data;
  },

  /**
   * Get exam stats (for instructor dashboard)
   */
  getExamStats: async (examId) => {
    const response = await apiClient.get(`/api/exams/${examId}/stats`);
    return response.data;
  },

  /**
   * Export grades as CSV
   */
  exportCSV: async (examId, includeJustifications = true, includePlagiarism = true) => {
    const response = await apiClient.get(`/api/export/${examId}/csv`, {
      params: { 
        include_justifications: includeJustifications,
        include_plagiarism: includePlagiarism
      },
      responseType: 'blob' // Important to receive binary data
    });
    return response.data;
  },

  /**
   * Export exam summary as JSON
   */
  exportJSON: async (examId) => {
    const response = await apiClient.get(`/api/export/${examId}/summary`);
    return response.data;
  },
};

export default examsAPI;
