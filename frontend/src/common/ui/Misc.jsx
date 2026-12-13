import { Link } from 'react-router-dom'
import { CloudUpload } from 'lucide-react'
import { useLanguage as useUiLanguage } from "../../i18n/LanguageContext";


export function BackLink({ to, children }) {
  return <Link to={to} className="u-back">← {children}</Link>
}

// tone: amber | red | blue
export function Notice({ tone = 'amber', title, children, className = '' }) {
  return (
    <div className={`u-notice u-notice--${tone} ${className}`.trim()}>
      {title && <strong>{title}</strong>}
      {children}
    </div>
  )
}

// items: [{ label, value }]
export function InfoGrid({ items, cols = 2 }) {
  const { t: uiT } = useUiLanguage()

  return (
    <dl className="u-info" style={{ '--cols': cols }}>
      {items.map((item) => (
        <div key={item.label}>
          <dt>{uiT(item.label)}</dt>
          <dd translate={item.translate === false ? 'no' : undefined}>{item.translate !== false && (item.translate === true || /^(Trạng thái|Giới tính|Vai trò|Hình thức|Mức độ|Ưu tiên|Status|Gender|Role|Payment method|Priority)$/i.test(item.label)) ? uiT(item.value) : item.value}</dd>
        </div>
      ))}
    </dl>
  )
}

// Vùng kéo thả / chọn tệp. onFiles nhận FileList.
export function DropZone({ title = 'Kéo thả tệp vào đây', hint, light, icon: Icon = CloudUpload, onFiles, accept, multiple }) {
  const { t: uiT } = useUiLanguage()

  return (
    <label className={light ? 'u-drop u-drop--light' : 'u-drop'}>
      <Icon size={20} />
      {uiT(title)}
      {hint && <small>{uiT(hint)}</small>}
      <input
        type="file"
        hidden
        accept={accept}
        multiple={multiple}
        onChange={(e) => e.target.files?.length && onFiles?.(e.target.files)}
      />
    </label>
  )
}
