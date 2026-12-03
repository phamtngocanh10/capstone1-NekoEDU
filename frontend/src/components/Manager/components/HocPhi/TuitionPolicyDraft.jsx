import { useEffect, useState } from 'react'
import { Btn, Card, CardHead, Chip, Notice } from '../../../../common/ui'
import { getTuitionPolicyDraft, operationError } from '../../../../api/finance'
import { vnd } from '../../../../common/format'

export function TuitionPolicyDraftContent({ policy }) {
  const safeDraft = policy?.status === 'DRAFT' && policy.effective_from === null
    && policy.automatic_application === false && policy.protect_existing_imported_records === true
  if (!safeDraft) return <Notice tone="amber" title="Cần kiểm tra trạng thái cấu hình học phí"><p>Chưa xác nhận được cấu hình dự thảo. Các quy định bên dưới chưa được áp dụng.</p></Notice>
  const { cycle, sibling_discount: sibling, student_absence: absence } = policy
  return <Card>
    <CardHead title="Quy định học phí đang chờ ngày hiệu lực" sub={`${cycle.sessions_per_cycle} buổi/chu kỳ · ${vnd(cycle.base_amount)}/học viên · ${cycle.sessions_per_week} buổi/tuần · ${cycle.session_duration_minutes} phút/buổi`}>
      <Chip tone="amber">Dự thảo · chưa áp dụng</Chip>
    </CardHead>
    <p className="u-faint">Đã ghi nhận quy định trung tâm xác nhận. Ngày hiệu lực chưa được chốt; cấu hình này chưa tự điều chỉnh hóa đơn hoặc giao dịch thực đã nhập.</p>
    <details className="ts-ops-details">
      <summary>Xem đầy đủ quy định đã xác nhận</summary>
      <ul>
        <li><strong>Chu kỳ:</strong> tính theo {cycle.sessions_per_cycle} buổi trong lịch học thực tế của từng lớp, không theo tháng dương lịch.</li>
        <li><strong>Anh/chị/em ruột:</strong> học viên đủ điều kiện, cùng theo học được giảm {sibling.percent}%. Khi một học viên nghỉ hẳn, ưu đãi của học viên còn lại kết thúc từ chu kỳ tiếp theo.</li>
        <li><strong>Học viên nghỉ buổi:</strong> {absence.no_reduction_allowance} buổi đầu không giảm học phí; từ buổi thứ {absence.no_reduction_allowance + 1}, mỗi buổi giảm 1/{cycle.sessions_per_cycle} học phí sau ưu đãi. Áp dụng cả nghỉ có phép và không phép.</li>
        <li><strong>Xử lý khoản giảm do học viên nghỉ:</strong> chưa thanh toán thì điều chỉnh chu kỳ hiện tại; đã thanh toán thì khấu trừ chu kỳ tiếp theo. Nghỉ học hẳn không hoàn lại học phí.</li>
        <li><strong>Trung tâm hủy buổi:</strong> không tính vào số buổi nghỉ của học viên; mỗi buổi giảm 1/{cycle.sessions_per_cycle} học phí sau ưu đãi. Chưa thanh toán thì điều chỉnh hóa đơn hiện tại; đã thanh toán thì Manager chọn hoàn tiền hoặc khấu trừ chu kỳ tiếp theo.</li>
        <li><strong>Lịch sử:</strong> buổi bị trung tâm hủy vẫn được lưu trong lịch học và lịch sử hệ thống.</li>
        <li><strong>Hiệu lực:</strong> chờ trung tâm xác nhận ngày áp dụng và hoàn tất điều kiện triển khai tính phí tự động.</li>
      </ul>
    </details>
  </Card>
}

export default function TuitionPolicyDraft() {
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
  if (state.loading) return <p className="u-faint" role="status">Đang tải quy định học phí dự thảo…</p>
  if (state.error) return <Notice tone="amber" title="Chưa tải được quy định học phí dự thảo"><p>{state.error}</p><Btn size="sm" variant="ghost" onClick={() => setRevision((value) => value + 1)}>Thử lại</Btn></Notice>
  return <TuitionPolicyDraftContent policy={state.policy} />
}
