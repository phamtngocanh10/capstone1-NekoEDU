
import { useLanguage as useUiLanguage } from "../i18n/LanguageContext";
export default function Input({ label, icon: Icon, ...props }) {
  const { t: uiT } = useUiLanguage()

  return (
    <label className="field">
      {label && <span className="field__label">{uiT(label)}</span>}
      <span className="field__box">
        {Icon && <Icon size={16} />}
        <input {...props} />
      </span>
    </label>
  )
}
