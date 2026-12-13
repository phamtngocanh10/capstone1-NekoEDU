import { useEffect, useState } from 'react'
import { Calculator, Sparkles } from 'lucide-react'
import { Btn, Card, CardHead, CheckRow, Chip, Notice, SelectField, TextField } from '../../../../common/ui'
import { ActionInsightBox } from '../../../../common/aiCopy'
import { vnd } from '../../../../common/format'
import { calculateEightSessionTuition } from '../../../../api/ai'
import { operationError } from '../../../../api/finance'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


export default function TuitionCalculatorCard() {
  const { t: uiT } = useUiLanguage()

  const [open, setOpen] = useState(false)
  const [form, setForm] = useState({
    level_group: 'Kid',
    has_sibling: false,
    absent_sessions_prev: 0,
    centre_cancelled_sessions: 0,
    additional_deduction: 0,
    prior_carry_over_vnd: 0,
    deduction_reference_id: '',
    applied_ids_text: '',
  })
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function runCalculation(current = form) {
    setLoading(true)
    setError('')
    try {
      const applied = String(current.applied_ids_text || '')
        .split(',')
        .map((item) => item.trim())
        .filter(Boolean)
      const data = await calculateEightSessionTuition({
        level_group: current.level_group,
        has_sibling: Boolean(current.has_sibling),
        absent_sessions_prev: Number(current.absent_sessions_prev) || 0,
        centre_cancelled_sessions: Number(current.centre_cancelled_sessions) || 0,
        additional_deduction: Math.max(0, Number(current.additional_deduction) || 0),
        prior_carry_over_vnd: Math.max(0, Number(current.prior_carry_over_vnd) || 0),
        deduction_reference_id: current.deduction_reference_id.trim() || null,
        applied_deduction_ids: applied,
      })
      setResult(data)
    } catch (failure) {
      setError(operationError(failure))
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    if (open && !result && !loading) {
      runCalculation(form)
    }
  }, [open])

  const update = (key, value) => setForm((prev) => ({ ...prev, [key]: value }))

  return (
    <Card>
      <CardHead
        title={uiT("Công cụ tính học phí chu kỳ 8 buổi")}
        sub={uiT("Áp dụng mức học phí theo nhóm tuổi (mức chuẩn Kid: 1.000.000đ/8 buổi) · Tự động tính ưu đãi anh/chị/em 10%, khấu trừ nghỉ trên 4 buổi, buổi trung tâm hủy và chuyển số dư kỳ sau")}
      >
        <div className="u-row">
          {result && (
            <Chip tone={result.available !== false ? 'green' : 'amber'}>
              {result.available !== false ? uiT("Theo quy định trung tâm") : uiT("Tính dự phòng nội bộ")}
            </Chip>
          )}
          <Btn size="sm" variant={open ? 'ghost' : 'soft'} icon={Calculator} onClick={() => setOpen((v) => !v)}>
            {open ? uiT("Thu gọn") : uiT("Mở công cụ tính học phí")}
          </Btn>
        </div>
      </CardHead>

      {open && (
        <div className="u-form" style={{ marginTop: 12 }}>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 12 }}>
            <SelectField
              label={uiT("Nhóm cấp độ")}
              value={form.level_group}
              onChange={(e) => update('level_group', e.target.value)}
              hint={uiT("Mức chuẩn Kid: 1.000.000đ/8 buổi")}
              options={[
                { value: 'Kindy', label: 'Kindy (900.000đ / 8 buổi)' },
                { value: 'Kid', label: 'Kid — mức chuẩn (1.000.000đ / 8 buổi)' },
                { value: 'Teen', label: 'Teen (1.200.000đ / 8 buổi)' },
              ]}
            />

            <TextField
              label={uiT("Số buổi nghỉ kỳ trước (0–8)")}
              type="number"
              min={0}
              max={8}
              value={form.absent_sessions_prev}
              onChange={(e) => update('absent_sessions_prev', Math.max(0, Math.min(8, Number(e.target.value) || 0)))}
            />

            <TextField
              label={uiT("Buổi trung tâm hủy (0–8)")}
              type="number"
              min={0}
              max={8}
              value={form.centre_cancelled_sessions}
              onChange={(e) => update('centre_cancelled_sessions', Math.max(0, Math.min(8, Number(e.target.value) || 0)))}
            />

            <TextField
              label={uiT("Số dư kỳ trước chuyển sang (VNĐ)")}
              type="number"
              min={0}
              step={50000}
              value={form.prior_carry_over_vnd}
              onChange={(e) => update('prior_carry_over_vnd', Math.max(0, Number(e.target.value) || 0))}
            />

            <TextField
              label={uiT("Giảm trừ khác / học bổng (VNĐ)")}
              type="number"
              min={0}
              step={50000}
              value={form.additional_deduction}
              onChange={(e) => update('additional_deduction', Math.max(0, Number(e.target.value) || 0))}
            />

            <TextField
              label={uiT("Mã đợt giảm trừ (tránh tính trùng)")}
              type="text"
              placeholder="VD: DED-2026-09-HS001"
              value={form.deduction_reference_id}
              onChange={(e) => update('deduction_reference_id', e.target.value)}
            />
          </div>

          <div className="u-row" style={{ flexWrap: 'wrap', gap: 14, justifyContent: 'space-between', alignItems: 'flex-end' }}>
            <CheckRow checked={Boolean(form.has_sibling)} onChange={(val) => update('has_sibling', val)}>{uiT("Có anh/chị/em ruột đang cùng theo học (giảm 10% học phí gốc)")}</CheckRow>
            <div className="u-row" style={{ gap: 10, alignItems: 'flex-end', flexWrap: 'wrap' }}>
              <div style={{ minWidth: 240 }}>
                <TextField
                  small
                  placeholder={uiT("Mã đã áp dụng (cách nhau dấu phẩy)")}
                  value={form.applied_ids_text}
                  onChange={(e) => update('applied_ids_text', e.target.value)}
                />
              </div>
              <Btn size="sm" icon={Sparkles} disabled={loading} onClick={() => runCalculation(form)}>
                {loading ? uiT("Đang tính…") : uiT("Tính học phí")}
              </Btn>
            </div>
          </div>

          {error && <Notice tone="red" title={uiT("Lỗi tính học phí")}><p>{uiT(error)}</p></Notice>}

          {result && (
            <div style={{ background: 'var(--surface-2, #f8fafc)', border: '1px solid var(--divider, #e2e8f0)', borderRadius: 12, padding: 14 }}>
              {result.double_count_prevented && (
                <Notice tone="amber" title={uiT("Đã chặn áp dụng trùng mã giảm trừ")}>
                  <p>{result.absent_deduction_reason}</p>
                </Notice>
              )}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 10, fontSize: 13 }}>
                <div><small className="u-faint">{uiT("Học phí gốc (")}{result.level_group})</small><div><strong>{vnd(result.base_fee_vnd)}</strong></div></div>
                <div><small className="u-faint">{uiT("Ưu đãi anh/chị/em (10%)")}</small><div className="u-good">−{vnd(result.sibling_discount_vnd)}</div></div>
                <div><small className="u-faint">{uiT("Sau ưu đãi anh/chị/em")}</small><div><strong>{vnd(result.cycle_base_fee_vnd)}</strong></div></div>
                <div><small className="u-faint">{uiT("Khấu trừ nghỉ >4 buổi")}</small><div className="u-good">−{vnd(result.absent_deduction_vnd)}</div></div>
                <div><small className="u-faint">{uiT("Khấu trừ trung tâm hủy")}</small><div className="u-good">−{vnd(result.centre_cancelled_deduction_vnd)}</div></div>
                <div><small className="u-faint">{uiT("Số dư kỳ trước áp dụng")}</small><div className="u-good">−{vnd(result.prior_carry_over_applied_vnd ?? 0)}</div></div>
                <div>
                  <small className="u-faint">{uiT("Thực thu chu kỳ này")}</small>
                  <div style={{ fontSize: 16, color: 'var(--primary-2, #0d7377)' }}><strong>{vnd(result.final_payable_vnd)}</strong></div>
                </div>
                <div>
                  <small className="u-faint">{uiT("Chuyển sang kỳ tiếp theo")}</small>
                  <div><strong>{vnd(result.next_cycle_carry_over_vnd ?? 0)}</strong></div>
                </div>
              </div>
              <small className="u-faint" style={{ display: 'block', marginTop: 8 }}>
                {result.absent_deduction_reason} {result.carry_over_note ? `· ${result.carry_over_note}` : ''}
              </small>
              {(result.next_cycle_carry_over_vnd ?? 0) > 0 && (
                <ActionInsightBox
                  items={`Học viên còn dư ${vnd(result.next_cycle_carry_over_vnd)} sau kỳ này — nhớ ghi chú để tự động trừ vào hóa đơn chu kỳ 8 buổi tiếp theo.`}
                />
              )}
            </div>
          )}
        </div>
      )}
    </Card>
  )
}
