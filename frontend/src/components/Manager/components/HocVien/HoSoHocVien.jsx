import { useCallback, useEffect, useState } from 'react'
import { useLocation, useParams, useNavigate } from 'react-router-dom'
import { Avatar, BackLink, Btn, Card, CardHead, Chip, InfoGrid, MiniStat } from '../../../../common/ui'
import { usePageHeader, useManager } from '../../layout/ManagerContext'
import { getManagedStudent } from '../../../../api/students'
import { getStudentAiEvaluation } from '../../../../api/ai'
import { apiError } from '../KhoaHoc/data'
import StudentAiEvaluationCard from './StudentAiEvaluationCard'
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


export default function HoSoHocVien() {
  const { t: uiT } = useUiLanguage()

  const { studentId } = useParams()
  const { state } = useLocation()
  const navigate = useNavigate()
  usePageHeader(uiT("Hồ sơ học viên"), uiT("Thông tin cá nhân, liên hệ, tiến độ học tập và đánh giá duy trì"))
  const { notify } = useManager()
  const [student, setStudent] = useState(null)
  const [aiState, setAiState] = useState({ loading: true, data: null, error: '' })

  const loadAll = useCallback((signal) => {
    setAiState((prev) => ({ ...prev, loading: true, error: '' }))
    getManagedStudent(studentId)
      .then((item) => {
        if (!signal?.aborted) setStudent(item)
      })
      .catch((error) => {
        if (!signal?.aborted) notify(apiError(error))
      })

    getStudentAiEvaluation(studentId, signal)
      .then((evalData) => {
        if (!signal?.aborted) setAiState({ loading: false, data: evalData, error: '' })
      })
      .catch((error) => {
        if (!signal?.aborted) setAiState((prev) => ({ loading: false, data: prev.data, error: apiError(error) }))
      })
  }, [studentId, notify])

  useEffect(() => {
    const controller = new AbortController()
    loadAll(controller.signal)

    // Tự động làm mới điểm đánh giá khi quay lại trang sau khi cập nhật điểm danh hoặc thu học phí
    const handleFocus = () => {
      if (document.visibilityState === 'visible') {
        loadAll(controller.signal)
      }
    }
    window.addEventListener('focus', handleFocus)
    document.addEventListener('visibilitychange', handleFocus)
    return () => {
      controller.abort()
      window.removeEventListener('focus', handleFocus)
      document.removeEventListener('visibilitychange', handleFocus)
    }
  }, [loadAll])

  const backTo = state?.backTo ?? '/hocvien'

  if (!student) return null

  return (
    <div className="u-page">
      <BackLink to={backTo}>{state?.backLabel ?? uiT("Học viên")}</BackLink>

      <Card className="hv-profile">
        <Avatar name={student.name} size={56} tone="soft" />
        <div className="u-grow">
          <h2 translate="no">{student.name}</h2>
          <p>{uiT("Mã HV:")}{' '}{student.id}{' '}{uiT("· Lớp")}{' '}{student.className}</p>
          <Chip tone={student.status === 'studying' ? 'green' : 'gray'}>{student.status === 'studying' ? uiT("Đang học") : uiT("Ngừng học")}</Chip>
        </div>
        <Btn variant="soft" onClick={() => navigate('/hocphi/lich-su', { state: { student: student } })}>{uiT("Xem lịch sử thanh toán")}</Btn>
      </Card>

      <div className="u-grid u-grid--2">
        <Card>
          <CardHead title={uiT("Thông tin cá nhân")} />
          <InfoGrid items={[
            { label: 'Họ và tên', value: student.name }, { label: 'Ngày sinh', value: student.birth || '—' },
            { label: 'Giới tính', value: student.gender }, { label: 'Ngày nhập học', value: student.joined },
            { label: 'Địa chỉ', value: student.address || '—' },
          ]} />
        </Card>
        <Card>
          <CardHead title={uiT("Phụ huynh & liên hệ")} />
          <InfoGrid cols={1} items={[
            { label: 'Phụ huynh', value: student.parent || '—' }, { label: 'SĐT phụ huynh', value: student.parentPhone || '—' }, { label: 'Email', value: student.email || '—' },
          ]} />
        </Card>
      </div>

      <div className="u-grid u-grid--3">
        <MiniStat label={uiT("Chuyên cần")} value={student.attendanceRate} lg />
        <MiniStat label={uiT("Điểm gần nhất (Giữa kỳ)")} value={student.latestScore} lg />
        <MiniStat label={uiT("Học phí kỳ này")} value={student.invoiceState === 'issued' ? uiT("{0}đ", undefined, { "0": student.balance.toLocaleString('vi-VN') }) : uiT("Chưa phát hành")} lg>
          <Chip tone={student.tuition === 'paid' ? 'green' : 'red'}>{student.tuition === 'paid' ? uiT("Đã đóng") : student.tuition === 'overdue' ? uiT("Quá hạn") : uiT("Chưa thanh toán")}</Chip>
        </MiniStat>
      </div>

      <StudentAiEvaluationCard
        evaluation={aiState.data}
        loading={aiState.loading}
        error={aiState.error}
        onRefresh={() => loadAll()}
      />

      <Card>
        <CardHead title={uiT("Lịch sử điểm danh gần đây")}>
          <div className="att-legend">
            <span><i className="u-dot u-dot--green" />{uiT("Có mặt")}</span>
            <span><i className="u-dot u-dot--red" />{uiT("Vắng / Đi trễ")}</span>
          </div>
        </CardHead>
        <div className="att-grid">
          {student.attendance.map(([date, label, late], idx) => (
            <div key={`${date}-${idx}`} className={late ? 'att-tile is-late' : 'att-tile'}><b>{date}</b><span>{uiT(label)}</span></div>
          ))}
        </div>
        <p className="u-faint" style={{ marginTop: 18, fontSize: 11.5 }}>{student.attendance.length}{' '}{uiT("buổi gần nhất · Lớp")}{' '}{student.className}</p>
      </Card>

      <Card>
        <CardHead
          title={uiT("Nhận xét của giảng viên")}
          sub={uiT("Ghi nhận quá trình học tập, thái độ trên lớp và tiến bộ của học viên")}
        />
        {Array.isArray(student.comments) && student.comments.length > 0 ? (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {student.comments.map((item) => (
              <div
                key={item.id}
                style={{
                  padding: '12px 14px',
                  borderRadius: 10,
                  border: '1px solid var(--border)',
                  background: 'var(--surface-raised)',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, flexWrap: 'wrap', marginBottom: 6 }}>
                  <strong>{item.author}</strong>
                  <span className="u-faint" style={{ fontSize: 12 }}>{uiT("Lớp")}{' '}{item.className} · {item.date}
                  </span>
                </div>
                <p style={{ margin: 0, fontSize: 13, lineHeight: 1.6, whiteSpace: 'pre-wrap' }}>{item.content}</p>
              </div>
            ))}
          </div>
        ) : (
          <p className="u-faint" style={{ margin: 0 }}>{uiT("Chưa có nhận xét nào từ giảng viên cho học viên này.")}</p>
        )}
      </Card>
    </div>
  )
}
