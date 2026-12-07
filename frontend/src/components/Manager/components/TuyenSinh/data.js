import { useEffect, useState } from 'react'
import { getAdmissionForecast } from '../../../../api/admissions'
import { operationError } from '../../../../api/finance'
import { normalizeAdmissionsData } from '../../../../api/dataProvenance'
import { useManager } from '../../layout/ManagerContext'

export const TABS = [
  { value: '', label: 'Tổng quan', title: 'Dự báo Tuyển sinh & Nhu cầu mở lớp' },
  { value: 'khach-tu-van', label: 'Hồ sơ khách tư vấn', title: 'Hồ sơ khách tư vấn & Chuyển đổi học viên' },
  { value: 'van-hanh', label: 'Dự báo vận hành', title: 'Dự báo Quy mô & Vận hành ngắn hạn' },
  { value: 'khoa', label: 'Khóa tiếp theo', title: 'Dự báo Tuyển sinh & Nhu cầu mở lớp' },
  { value: 'thang', label: 'Tháng tiếp theo', title: 'Kế hoạch Tuyển sinh tháng tới' },
  { value: 'nam', label: 'Năm tiếp theo', title: 'Kế hoạch Tuyển sinh & Nhân sự 12 tháng' },
  { value: 'tai-dang-ky', label: 'Tái đăng ký', title: 'Theo dõi Tái đăng ký & Giữ chân học viên' },
  { value: 'nghi-hoc', label: 'Nghỉ học', title: 'Theo dõi Tái đăng ký & Giữ chân học viên' },
  { value: 'giam-sat', label: 'Giám sát hệ thống', title: 'Giám sát độ ổn định & Chất lượng dữ liệu' },
]
export const SUBTITLE = 'Hỗ trợ lập kế hoạch tuyển sinh, mở lớp, giữ chân học viên và theo dõi tài chính trung tâm'

export const G = 'var(--success-fill)', A = 'var(--warning-fill)', R = 'var(--danger)', B = 'var(--primary)', D = '#1a6fc9'

const EMPTY = {
  REENROLL: [], DROPOUT_TREND: [], OVERVIEW_KPIS: [
    { label: 'Tỉ lệ tái đăng ký', value: '—', accent: G },
    { label: 'Tỉ lệ nghỉ học', value: '—', accent: R },
    { label: 'Tỉ lệ chuyển đổi', value: '—', accent: D },
    { label: 'Tỉ lệ lấp đầy lớp', value: '—', accent: A },
  ],
  FORECASTS: [], PROPOSALS: [], COURSE_FORECAST: [], BASIS: [], NEXT_COURSE_ACTIONS: [],
  MONTHS: [], BY_COURSE_T10: [], WEEKS: [], YEAR: [], QUARTERS: [], STRATEGY: [],
  SOURCES_CONVERSION: [], LEVELS_DEMAND: [],
  AT_RISK_ENROLL: [], REASONS: [], DROPOUT_BY_COURSE: [], DROPOUT_RISK: [], summary: {},
  COURSE_SUMMARY: {}, MONTH_SUMMARY: {}, YEAR_SUMMARY: {},
  ENROLLMENT_HISTORY: [], DATA_STATUS: null,
}
export function useAdmissions() {
  const { notify } = useManager()
  const [data, setData] = useState(EMPTY)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  async function refresh() {
    setLoading(true)
    setError('')
    try {
      const result = await getAdmissionForecast('overview')
      setData(normalizeAdmissionsData(result, EMPTY))
    } catch (failure) {
      setData(EMPTY)
      setError(operationError(failure))
      throw failure
    } finally {
      setLoading(false)
    }
  }
  useEffect(() => { refresh().catch((error) => notify(operationError(error))) }, [])
  return { ...data, G, A, R, B, D, refresh, loading, error }
}
