import { logout } from '../../../api/profile';

export function isStudentParentLoggedIn() {
  try {
    const account = JSON.parse(localStorage.getItem('neko-auth-user'));
    return Boolean(localStorage.getItem('access_token')) && account?.role === 'StudentParent';
  } catch { return false; }
}

export async function logoutStudentParent() {
  await logout();
  localStorage.removeItem('access_token');
  localStorage.removeItem('neko-auth-user');
}
