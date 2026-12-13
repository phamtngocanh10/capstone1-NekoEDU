import { useEffect, useState } from 'react'
import { Btn, Card, CardHead, Chip, Notice } from '../../../../common/ui'
import { getTuitionPolicyDraft, operationError } from '../../../../api/finance'
import { vnd } from '../../../../common/format'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


export function TuitionPolicyDraftContent({ policy }) {
  const { t: uiT } = useUiLanguage()

  const safeDraft = policy?.status === 'DRAFT' && policy.effective_from === null
    && policy.automatic_application === false && policy.protect_existing_imported_records === true
  if (!safeDraft) return <Notice tone="amber" title={uiT("Cần kiểm tra trạng thái cấu hình học phí")}><p>{uiT("Chưa xác nhận được cấu hình dự thảo. Các quy định bên dưới chưa được áp dụng.")}</p></Notice>
  const { cycle, sibling_discount: sibling, student_absence: absence } = policy
  return <Card>
    <CardHead title={uiT("Quy định học phí đang chờ ngày hiệu lực")} sub={uiT("{0} buổi/chu kỳ · {1}/học viên · {2} buổi/tuần · {3} phút/buổi", undefined, { "0": cycle.sessions_per_cycle, "1": vnd(cycle.base_amount), "2": cycle.sessions_per_week, "3": cycle.session_duration_minutes })}>
      <Chip tone="amber">{uiT("Dự thảo · chưa áp dụng")}</Chip>
    </CardHead>
    <p className="u-faint">{uiT("Đã ghi nhận quy định trung tâm xác nhận. Ngày hiệu lực chưa được chốt; cấu hình này chưa tự điều chỉnh hóa đơn hoặc giao dịch thực đã nhập.")}</p>
    <details className="ts-ops-details">
      <summary>{uiT("Xem đầy đủ quy định đã xác nhận")}</summary>
      <ul>
        <li><strong>{uiT("Chu kỳ:")}</strong>{' '}{uiT("tính theo")}{' '}{cycle.sessions_per_cycle}{' '}{uiT("buổi trong lịch học thực tế của từng lớp, không theo tháng dương lịch.")}</li>
        <li><strong>{uiT("Anh/chị/em ruột:")}</strong>{' '}{uiT("học viên đủ điều kiện, cùng theo học được giảm")}{' '}{sibling.percent}{uiT("%. Khi một học viên nghỉ hẳn, ưu đãi của học viên còn lại kết thúc từ chu kỳ tiếp theo.")}</li>
        <li><strong>{uiT("Học viên nghỉ buổi:")}</strong> {absence.no_reduction_allowance}{' '}{uiT("buổi đầu không giảm học phí; từ buổi thứ")}{' '}{absence.no_reduction_allowance + 1}{uiT(", mỗi buổi giảm 1/")}{cycle.sessions_per_cycle}{' '}{uiT("học phí sau ưu đãi. Áp dụng cả nghỉ có phép và không phép.")}</li>
        <li><strong>{uiT("Xử lý khoản giảm do học viên nghỉ:")}</strong>{' '}{uiT("chưa thanh toán thì điều chỉnh chu kỳ hiện tại; đã thanh toán thì khấu trừ chu kỳ tiếp theo. Nghỉ học hẳn không hoàn lại học phí.")}</li>
        <li><strong>{uiT("Trung tâm hủy buổi:")}</strong>{' '}{uiT("không tính vào số buổi nghỉ của học viên; mỗi buổi giảm 1/")}{cycle.sessions_per_cycle}{' '}{uiT("học phí sau ưu đãi. Chưa thanh toán thì điều chỉnh hóa đơn hiện tại; đã thanh toán thì Manager chọn hoàn tiền hoặc khấu trừ chu kỳ tiếp theo.")}</li>
        <li><strong>{uiT("Lịch sử:")}</strong>{' '}{uiT("buổi bị trung tâm hủy vẫn được lưu trong lịch học và lịch sử hệ thống.")}</li>
        <li><strong>{uiT("Hiệu lực:")}</strong>{' '}{uiT("chờ trung tâm xác nhận ngày áp dụng và hoàn tất điều kiện triển khai tính phí tự động.")}</li>
      </ul>
    </details>
  </Card>
}

export default function TuitionPolicyDraft() {
  const { t: uiT } = useUiLanguage()

  const [state, setState] = useState({ loading: true, policy: null, error: '' })
  const [revision, setRevision] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    setState({ loading: true, policy: null, error: '' })
    getTuitionPolicyDraft(controller.signal).then((policy) => {
      if (!controller.signal.aborted) setState({ loading: false, policy, error: '' })
    }).catch((error) => {
      if (!controller.signal.aborted) setState({ loading: false, policy: null, error: operationError(error) })
    })
    return () => controller.abort()
  }, [revision])
  if (state.loading) return <p className="u-faint" role="status">{uiT("Đang tải quy định học phí dự thảo…")}</p>
  if (state.error) return <Notice tone="amber" title={uiT("Chưa tải được quy định học phí dự thảo")}><p>{state.error}</p><Btn size="sm" variant="ghost" onClick={() => setRevision((value) => value + 1)}>{uiT("Thử lại")}</Btn></Notice>
  return <TuitionPolicyDraftContent policy={state.policy} />
}
