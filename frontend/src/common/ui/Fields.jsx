import { useId, useState } from 'react'
import { Check, ChevronDown, Eye, EyeOff } from 'lucide-react'
import { useLanguage as useUiLanguage } from "../../i18n/LanguageContext";


const optionOf = (option) => (typeof option === 'string' ? { value: option, label: option } : option)

function Shell({ label, required, full, hint, error, htmlFor, children }) {
  const { t: uiT } = useUiLanguage()

  return (
    <div className={full ? 'u-field u-field--full' : 'u-field'}>
      {label && <label className="u-field__label" htmlFor={htmlFor}>{uiT(label)}{required && <b> *</b>}</label>}
      {children}
      {typeof error === 'string' && error && (
        <span role="alert" style={{ color: 'var(--danger, #dc2626)', fontSize: 12, marginTop: 2 }}>
          {uiT(error)}
        </span>
      )}
      {hint && <span className="u-field__hint">{uiT(hint)}</span>}
    </div>
  )
}

export function TextField({ label, icon: Icon, required, full, hint, error, trailing, small, onControlClick, ...input }) {
  const { t: uiT } = useUiLanguage()

  const id = useId()
  return (
    <Shell label={uiT(label)} required={required} full={full} hint={uiT(hint)} error={uiT(error)} htmlFor={id}>
      <div
        className={['u-control', error && 'u-control--error', small && 'u-control--sm'].filter(Boolean).join(' ')}
        onClick={onControlClick}
      >
        {Icon && <Icon size={16} />}
        <input id={id} {...input} placeholder={uiT(input.placeholder)} aria-label={uiT(input['aria-label'])} />
        {trailing}
      </div>
    </Shell>
  )
}

export function PasswordField(props) {
  const { t: uiT } = useUiLanguage()

  const [show, setShow] = useState(false)
  return (
    <TextField
      {...props}
      type={show ? 'text' : 'password'}
      trailing={
        <button type="button" className="u-eye" onClick={() => setShow((s) => !s)} aria-label={show ? uiT("Ẩn mật khẩu") : uiT("Hiện mật khẩu")}>
          {show ? <EyeOff size={15} /> : <Eye size={15} />}
        </button>
      }
    />
  )
}

// options: ['A', 'B'] hoặc [{ value, label }]
export function SelectField({ label, icon: Icon, options, required, full, hint, error, placeholder, small, translateOptions = true, ...select }) {
  const { t: uiT } = useUiLanguage()

  const id = useId()
  const choices = options.map(optionOf)
  return (
    <Shell label={uiT(label)} required={required} full={full} hint={uiT(hint)} error={uiT(error)} htmlFor={id}>
      <div className={['u-control', error && 'u-control--error', small && 'u-control--sm'].filter(Boolean).join(' ')}>
        {Icon && <Icon size={16} />}
        <select id={id} {...select}>
          {placeholder && <option value="">{uiT(placeholder)}</option>}
          {choices.map((option) => (
            <option key={option.value} value={option.value} disabled={option.disabled} translate={translateOptions === false || option.translate === false ? 'no' : undefined}>{translateOptions === false || option.translate === false ? option.label : uiT(option.label)}</option>
          ))}
        </select>
        <ChevronDown size={14} />
      </div>
    </Shell>
  )
}

export function TextAreaField({ label, required, full = true, error, ...area }) {
  const { t: uiT } = useUiLanguage()

  const id = useId()
  return (
    <Shell label={uiT(label)} required={required} full={full} error={uiT(error)} htmlFor={id}>
      <div className={['u-control u-control--area', error && 'u-control--error'].filter(Boolean).join(' ')}>
        <textarea id={id} rows={2} {...area} placeholder={uiT(area.placeholder)} aria-label={uiT(area['aria-label'])} />
      </div>
    </Shell>
  )
}

// Chọn 1 trong n dạng thẻ (Giới tính, Hình thức thanh toán, Vai trò...). options: [{ value, label, danger? }]
export function RadioChips({ label, options, value, onChange, cols = options.length, full }) {
  const { t: uiT } = useUiLanguage()

  const choices = options.map(optionOf)
  return (
    <Shell label={uiT(label)} full={full}>
      <div className="u-radios" style={{ '--cols': cols }} role="radiogroup" aria-label={uiT(label)}>
        {choices.map((option) => (
          <button
            key={option.value}
            type="button"
            role="radio"
            aria-checked={value === option.value}
            className={['u-radio-card', value === option.value && 'is-on', option.danger && 'is-danger'].filter(Boolean).join(' ')}
            onClick={() => onChange(option.value)}
          >
            <span className="u-radio" />
            {option.translate === false ? option.label : uiT(option.label)}
          </button>
        ))}
      </div>
    </Shell>
  )
}

export const WEEKDAYS = ['T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN']

export function DayToggles({ label, value = [], onChange, full = true, shape = 'circle', error, required }) {
  const { t: uiT } = useUiLanguage()

  function toggleDay(day) {
    const nextDays = value.includes(day)
      ? value.filter((selectedDay) => selectedDay !== day)
      : [...value, day]
    onChange(nextDays)
  }
  return (
    <Shell label={uiT(label)} full={full} error={uiT(error)} required={required}>
      <div className="u-days">
        {WEEKDAYS.map((day) => (
          <button
            key={day}
            type="button"
            aria-pressed={value.includes(day)}
            className={['u-day', shape === 'box' && 'u-day--box', value.includes(day) && 'is-on'].filter(Boolean).join(' ')}
            onClick={() => toggleDay(day)}
          >
            {uiT(day)}
          </button>
        ))}
      </div>
    </Shell>
  )
}

// tone: warn | danger (đổi màu khi tick)
export function CheckRow({ checked, onChange, disabled, tone, children }) {
  return (
    <label className={['u-check', tone && `u-check--${tone}`].filter(Boolean).join(' ')}>
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange?.(e.target.checked)} />
      <span className="u-check__box"><Check size={12} strokeWidth={3} /></span>
      {children}
    </label>
  )
}

export function Switch({ checked, onChange, label }) {
  const { t: uiT } = useUiLanguage()

  return (
    <button type="button" role="switch" aria-checked={checked} aria-label={uiT(label)} className={checked ? 'u-switch is-on' : 'u-switch'} onClick={() => onChange(!checked)} />
  )
}
