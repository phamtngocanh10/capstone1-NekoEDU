import { logout } from '../../../api/profile';

export function getAssistantAccount() {
  try {
    const account = JSON.parse(localStorage.getItem('neko-auth-user'));
    if (account?.role === 'Teaching Assistant') return account;
  } catch { /* An invalid session must be authenticated again. */ }
  return { name: '', phone: '', email: '', address: '', joined: '', role: 'Teaching Assistant' };
}

export function isAssistantLoggedIn() {
  return Boolean(localStorage.getItem('access_token')) && getAssistantAccount().id != null;
}

let logoutRequest;
export function logoutAssistant() {
  if (!logoutRequest) logoutRequest = logout().then(() => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('neko-auth-user');
  }).finally(() => { logoutRequest = null; });
  return logoutRequest;
}
