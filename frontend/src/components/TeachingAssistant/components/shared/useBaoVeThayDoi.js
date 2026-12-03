import { useContext, useEffect, useRef } from 'react';
import { UNSAFE_NavigationContext } from 'react-router-dom';

export default function useUnsavedChanges(
  hasUnsavedChanges,
  {
    allowNavigationRef,
    message = 'Bạn có thay đổi chưa lưu. Rời trang và bỏ các thay đổi này?',
  } = {}
) {
  // BrowserRouter has no data-router blocker. Guard its navigation methods
  // without replacing the existing application router.
  const { navigator } = useContext(UNSAFE_NavigationContext);
  const state = useRef({ hasUnsavedChanges, message, allowNavigationRef });
  state.current = { hasUnsavedChanges, message, allowNavigationRef };

  useEffect(() => {
    const canLeave = () => {
      const current = state.current;
      return !current.hasUnsavedChanges || current.allowNavigationRef?.current || window.confirm(current.message);
    };
    const originalPush = navigator.push;
    const originalReplace = navigator.replace;
    function push(...args) { if (canLeave()) return originalPush.apply(navigator, args); }
    function replace(...args) { if (canLeave()) return originalReplace.apply(navigator, args); }
    navigator.push = push;
    navigator.replace = replace;
    function warnBeforeUnload(event) {
      const current = state.current;
      if (!current.hasUnsavedChanges || current.allowNavigationRef?.current) return;
      event.preventDefault();
      event.returnValue = '';
    }
    window.addEventListener('beforeunload', warnBeforeUnload);
    return () => {
      if (navigator.push === push) navigator.push = originalPush;
      if (navigator.replace === replace) navigator.replace = originalReplace;
      window.removeEventListener('beforeunload', warnBeforeUnload);
    };
  }, [navigator]);
}
