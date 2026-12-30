import apiClient from './client';

/**
 * Compare the AI's marks with a teacher's
 */
export const accuracyAPI = {
  /**
   * CSV with the graded answers and an empty teacher_marks column
   */
  downloadSheet: async (examId) => {
    const response = await apiClient.get(`/api/accuracy/${examId}/sheet`, { responseType: 'blob' });
    return response.data;
  },

  /**
   * Upload the filled sheet and get the comparison
   */
  compare: async (examId, file) => {
    const formData = new FormData();
    formData.append('file', file);
    const response = await apiClient.post(`/api/accuracy/${examId}`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    });
    return response.data;
  },
};

export default accuracyAPI;
