import { createContext, useContext, useEffect, useState } from 'react';
import { apiGiangVien } from '../../../api/giangvien';
import { useLanguage as useUiLanguage } from "../../../i18n/LanguageContext";


const NguCanhLopHoc = createContext([]);
export function useLopGiangDay() {
  return useContext(NguCanhLopHoc);
}
export function CungCapLopHoc({ children }) {
  const { t: uiT } = useUiLanguage()

  const [classes, setClasses] = useState(null);
  const [error, setError] = useState('');
  const [version, setVersion] = useState(0);
  useEffect(() => {
    let active = true;
    setError('');
    async function loadClasses() {
      try {
        const data = await apiGiangVien.classes();
        if (active) setClasses(data);
      } catch (err) {
        if (active) setError(err.message);
      }
    }
    loadClasses();
    return () => { active = false; };
  }, [version]);
  if (error) {
    return (
      <div className="lc-pad" role="alert">
        {uiT(error)}<button onClick={() => setVersion(current => current + 1)}>{uiT("Thử lại")}</button>
      </div>
    );
  }
  if (!classes) return <p className="lc-pad" role="status">{uiT("Đang tải lớp học…")}</p>;
  return <NguCanhLopHoc.Provider value={classes}>{children}</NguCanhLopHoc.Provider>;
}
