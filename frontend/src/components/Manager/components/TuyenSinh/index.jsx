import { useNavigate, useParams } from 'react-router-dom'
import { Pills } from '../../../../common/ui'
import { usePageHeader } from '../../layout/ManagerContext'
import { SUBTITLE, TABS, useAdmissions } from './data'
import { TabKhoa, TabNam, TabNghiHoc, TabTaiDangKy, TabThang, TabTongQuan } from './tabs'
import OperationalForecast from './OperationalForecast'
import AiGovernanceTab from './AiGovernanceTab'
import LeadsTab from './LeadsTab'
import { useLanguage } from '../../../../i18n/LanguageContext'

// Tuyển sinh và dự báo vận hành (đường dẫn /tuyensinh/:tab).
export default function TuyenSinh() {
  const { t } = useLanguage()
  const { tab = '' } = useParams()
  const navigate = useNavigate()
  const current = TABS.find((t) => t.value === tab) ?? TABS[0]
  usePageHeader(t(current.title), t(SUBTITLE))
  const go = (value) => navigate(value ? `/tuyensinh/${value}` : '/tuyensinh')
  // Nâng state tuyển sinh lên cha để chuyển tab con không gọi lặp API /admissions/forecast/overview
  const admissions = useAdmissions()

  return (
    <div className="u-page">
      <Pills items={TABS} value={current.value} onChange={go} large />
      {current.value === '' && <TabTongQuan onTab={go} data={admissions} />}
      {current.value === 'khach-tu-van' && <LeadsTab admissions={admissions} />}
      {current.value === 'van-hanh' && <OperationalForecast />}
      {current.value === 'khoa' && <TabKhoa data={admissions} />}
      {current.value === 'thang' && <TabThang data={admissions} />}
      {current.value === 'nam' && <TabNam data={admissions} />}
      {current.value === 'tai-dang-ky' && <TabTaiDangKy data={admissions} />}
      {current.value === 'nghi-hoc' && <TabNghiHoc data={admissions} />}
      {current.value === 'giam-sat' && <AiGovernanceTab />}
    </div>
  )
}
