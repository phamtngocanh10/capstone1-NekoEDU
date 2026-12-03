import apiClient from './client';

export const ERROR_CODES = Object.freeze({
  VERSION_CONFLICT: 'PHIEN_BAN_CU',
  GRANT_CLOSED: 'QUYEN_DA_DONG',
});

async function result(request) {
  try {
    return (await request).data;
  } catch (error) {
    const status = error.response?.status;
    if (status === 409) error.code = ERROR_CODES.VERSION_CONFLICT;
    if (status === 403) error.code = ERROR_CODES.GRANT_CLOSED;
    throw error;
  }
}

const id = encodeURIComponent;
export const assistantData = {
  getWorkspace: () => result(apiClient.get('/assistant/workspace')),
  getSupportSchedule: (date, end = date) => result(apiClient.get('/assistant/sessions', { params: { date, end } })),
  getClassStudents: classId => result(apiClient.get(`/assistant/classes/${id(classId)}/students`)),
  getAttendance: sessionId => result(apiClient.get(`/assistant/sessions/${id(sessionId)}/attendance`)),
  saveAttendance: (sessionId, body) => result(apiClient.put(`/assistant/sessions/${id(sessionId)}/attendance`, body)),
  createGradingRequest: body => result(apiClient.post('/assistant/grading-requests', body)),
  getGradeDraft: grantId => result(apiClient.get(`/assistant/grants/${id(grantId)}/draft`)),
  saveGradeDraft: (grantId, body) => result(apiClient.put(`/assistant/grants/${id(grantId)}/draft`, body)),
  submitGrades: (grantId, body) => result(apiClient.post(`/assistant/grants/${id(grantId)}/submissions`, body)),
  async getNotifications() {
    const data = await result(apiClient.get('/notifications'));
    return { ...data, items: data.items.map(item => ({ ...item, content: item.text })) };
  },
  markAllNotificationsRead: () => result(apiClient.post('/notifications/read-all')),
};

export async function getAttendanceSession({ sessionId, classId, date }) {
  // Resolve IDs on the server so both the session and its roster stay in the TA's scope.
  return result(apiClient.get('/assistant/attendance-session', { params: { sessionId, classId, date } }));
}
