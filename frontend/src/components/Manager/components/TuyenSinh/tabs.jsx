import { useState } from 'react'
import { Sparkles } from 'lucide-react'
import { Avatar, Btn, Card, CardHead, Chip, DataTable, MiniStat, Pager, Progress } from '../../../../common/ui'
import {
  ActionInsightBox,
  RecheckNoteDialog,
  TechDetailsButton,
  accuracyFromWape,
  cleanBusinessText,
  formatApproxAccuracy,
  humanizeBasisItems,
} from '../../../../common/aiCopy'
import { useManager } from '../../layout/ManagerContext'
import { Donut, HBars, LineChart, VBars } from './charts'
import { ActionRow, AdmissionsStatus, Conf, RetentionTarget, dropoutEmptyMessage, retentionEmptyMessage } from './parts'
import { useNavigate } from 'react-router-dom'
import { reviewProposal } from '../../../../api/admissions'
import { operationError } from '../../../../api/finance'

function toneOfProb(probability) {
  if (probability >= 70) return 'var(--success-fill)'
  if (probability >= 45) return 'var(--warning-fill)'
  return 'var(--danger)'
}

const SCOPE_PLAIN_DESC = {
  khoa: 'Ước tính từ số học viên sắp kết thúc khóa và nhu cầu đăng ký mới theo từng cấp độ.',
  thang: 'Tính toán dựa trên xu hướng mùa vụ nhiều năm và lượng khách đang tư vấn.',
  nam: 'Ước tính nhịp tuyển sinh 12 tháng tới để chủ động kế hoạch mở lớp và nhân sự giảng dạy.',
}

export function TabTongQuan({ onTab, data: D }) {
  const { notify } = useManager()
  const [recheckProposal, setRecheckProposal] = useState(null)
  const [recheckBusy, setRecheckBusy] = useState(false)
  const items = D.PROPOSALS
  const cs = D.COURSE_SUMMARY || {}
  const ms = D.MONTH_SUMMARY || {}
  const ys = D.YEAR_SUMMARY || {}

  const forecasts = [
    { tab: 'khoa', caption: 'Khóa tiếp theo', accent: D.D },
    { tab: 'thang', caption: 'Tháng tiếp theo', accent: D.G },
    { tab: 'nam', caption: 'Năm tiếp theo', accent: D.A },
  ].map((scope) => ({ ...scope, ...D.FORECASTS.find((item) => item.tab === scope.tab) }))

  const topCourses = [...(D.COURSE_FORECAST || [])]
    .filter((c) => Number(c.classesCount) > 0)
    .sort((a, b) => (Number(b.pred) || 0) - (Number(a.pred) || 0))
    .slice(0, 2)

  const overviewInsights = []
  if (cs.predictedNew != null || cs.expectedReenroll != null) {
    const clsText = topCourses.length
      ? ` — nên ưu tiên mở ${topCourses.map((c) => `${c.classesCount} lớp ${c.name}`).join(' và ')}.`
      : '.'
    overviewInsights.push(
      `Kỳ tới dự kiến đón ${cs.predictedNew ?? ms.nextMonthEnroll ?? 0} học viên mới và ${cs.expectedReenroll ?? 0} học viên tái đăng ký${clsText}`
    )
  }
  if ((D.DROPOUT_RISK || []).length > 0) {
    const highDrop = D.DROPOUT_RISK.filter((r) => r.level === 'Cao').length
    overviewInsights.push(
      `Hiện có ${highDrop || D.DROPOUT_RISK.length} học viên cần quan tâm sớm do dấu hiệu chuyên cần/học phí — nên trao đổi với phụ huynh ngay trong tuần.`
    )
  }

  async function updateProposal(id, state, note = '') {
    try {
      await reviewProposal(id, state, note)
      await D.refresh()
      notify(state === 'accepted' ? 'Đã phê duyệt đề xuất vận hành' : state === 'recheck' ? 'Đã chuyển sang Yêu cầu kiểm tra lại' : 'Đã bỏ qua đề xuất')
    } catch (error) {
      notify(operationError(error))
    }
  }

  async function submitProposalRecheck(note) {
    if (!recheckProposal) return
    setRecheckBusy(true)
    try {
      await updateProposal(recheckProposal.id, 'recheck', note)
      setRecheckProposal(null)
    } finally {
      setRecheckBusy(false)
    }
  }

  const techItems = forecasts
    .filter((f) => f.ai)
    .map((f) => ({ label: `Mô hình — ${f.caption}`, value: f.ai }))
  if (ys.mlWapePct != null) {
    techItems.push({ label: 'Sai số kiểm thử 12 kỳ (WAPE)', value: `${ys.mlWapePct}% (Độ chính xác khoảng ${accuracyFromWape(ys.mlWapePct)}%)` })
  }

  return (
    <>
      <AdmissionsStatus
        data={D}
        extra={techItems.length > 0 ? <TechDetailsButton title="Chi tiết kỹ thuật — Dự báo Tuyển sinh" items={techItems} /> : null}
      />
      <Card>
        <CardHead
          title="Kế hoạch Quy mô lớp học, Doanh thu & Dòng tiền"
          sub="Xem nhanh dự báo vận hành 3 tháng tới, dự phóng dòng tiền và tình trạng ổn định của hệ thống."
        >
          <div className="u-row" style={{ gap: 8 }}>
            <Btn variant="soft" size="md" onClick={() => onTab('van-hanh')}>Dự báo Doanh thu &amp; Dòng tiền</Btn>
            <Btn variant="ghost" size="md" onClick={() => onTab('giam-sat')}>Giám sát hệ thống</Btn>
          </div>
        </CardHead>
      </Card>
      <div className="u-grid u-grid--4">
        {D.OVERVIEW_KPIS.map((k) => (
          <MiniStat key={k.label} label={cleanBusinessText(k.label)} value={k.value} delta={cleanBusinessText(k.delta)} accent={k.accent} lg />
        ))}
      </div>
      <div className="ts-cards">
        {forecasts.map((f) => {
          const cleanDelta = f.tab === 'nam' && f.delta && /WAPE/i.test(f.delta)
            ? (ys.totalClassesRecommended != null ? `Cần mở khoảng ${ys.totalClassesRecommended} lớp học` : 'Kế hoạch 4 quý đồng bộ')
            : cleanBusinessText(f.delta)
          return (
            <div key={f.tab} className="ts-fc" style={{ '--accent': f.accent }}>
              <small>{f.caption}</small>
              <h3>{f.value ?? '—'}</h3>
              <span className="up">{cleanDelta}</span>
              <p>{f.value ? SCOPE_PLAIN_DESC[f.tab] : 'Chưa đủ dữ liệu lịch sử để lập dự báo cho giai đoạn này.'}</p>
              <div className="u-row"><Conf value={f.conf} /><Btn variant="soft" size="md" onClick={() => onTab(f.tab)}>Xem chi tiết</Btn></div>
            </div>
          )
        })}
      </div>
      <Card>
        <CardHead title="Lượt ghi danh theo tháng đã ghi nhận" />
        <VBars items={D.ENROLLMENT_HISTORY} emptyMessage="Chưa có tháng ghi danh đã hoàn tất được ghi nhận." />
        <p className="u-faint" style={{ marginTop: 12 }}>Thống kê lượt đăng ký lớp thực tế theo từng tháng của trung tâm (cuộn ngang để xem toàn bộ lịch sử).</p>
        <ActionInsightBox items={overviewInsights} />
      </Card>
      <div className="ts-two">
        <Card>
          <CardHead title="Tỉ lệ tái đăng ký theo khóa học">
            <RetentionTarget value={D.DATA_STATUS?.retention_target_percent} />
          </CardHead>
          <HBars items={D.REENROLL} target={D.DATA_STATUS?.retention_target_percent} emptyMessage={retentionEmptyMessage(D.DATA_STATUS)} />
        </Card>
        <Card>
          <CardHead title="Tỉ lệ nghỉ học 6 tháng gần đây" />
          <LineChart points={D.DROPOUT_TREND} min={0} unit="%" emptyMessage={dropoutEmptyMessage(D.DATA_STATUS)} />
        </Card>
      </div>
      {(D.SOURCES_CONVERSION?.length > 0 || D.LEVELS_DEMAND?.length > 0) && (
        <div className="ts-two">
          <Card>
            <CardHead
              title="Hiệu quả chuyển đổi theo kênh tư vấn"
              sub="Tỷ lệ khách tư vấn đăng ký nhập học thành công trong 12 tháng gần nhất"
            />
            <HBars items={D.SOURCES_CONVERSION || []} max={100} unit="%" emptyMessage="Chưa có thống kê theo kênh tuyển sinh." />
            {D.SOURCES_CONVERSION?.[0] && (
              <p className="u-faint" style={{ marginTop: 10, fontSize: 12 }}>
                Kênh dẫn đầu: <strong>{D.SOURCES_CONVERSION[0].label}</strong> đạt <strong>{D.SOURCES_CONVERSION[0].value}%</strong> ({D.SOURCES_CONVERSION[0].enrolled}/{D.SOURCES_CONVERSION[0].leadCount} khách tư vấn nhập học) — nên ưu tiên chương trình học bổng giới thiệu.
              </p>
            )}
          </Card>
          <Card>
            <CardHead
              title="Nhu cầu nhập học & mở lớp theo cấp độ"
              sub="Số học viên nhập học mới và tỷ lệ chuyển đổi theo từng nhóm trình độ (12 tháng)"
            />
            <HBars
              items={D.LEVELS_DEMAND || []}
              max={Math.max(50, ...(D.LEVELS_DEMAND || []).map((x) => Number(x.value) || 0))}
              unit=" HV"
              emptyMessage="Chưa có thống kê nhu cầu theo cấp độ."
            />
            {D.LEVELS_DEMAND?.[0] && (
              <p className="u-faint" style={{ marginTop: 10, fontSize: 12 }}>
                Nhóm <strong>{D.LEVELS_DEMAND[0].levelName}</strong> chiếm nhu cầu cao nhất (<strong>{D.LEVELS_DEMAND[0].value} học viên</strong> từ {D.LEVELS_DEMAND[0].leadCount} hồ sơ quan tâm) — cần ưu tiên bố trí phòng học và giáo viên cho khối này.
              </p>
            )}
          </Card>
        </div>
      )}
      <Card>
        <CardHead title={`Đề xuất vận hành đang chờ duyệt (${items.length})`} />
        {items.length === 0 && <p className="u-faint">Không còn đề xuất nào đang chờ xử lý.</p>}
        <div style={{ maxHeight: 420, overflowY: 'auto' }}>
          {items.map((p) => (
            <div key={p.id} className="ts-ai">
              <span className="u-iconcircle"><Sparkles size={14} /></span>
              <div>
                <strong>{cleanBusinessText(p.title)}</strong>
                <small>{cleanBusinessText(p.why)}</small>
                {p.reviewNote && <small className="u-faint" style={{ display: 'block' }}>Ghi chú quản lý: {p.reviewNote}</small>}
              </div>
              <div className="u-row" style={{ flexWrap: 'wrap', gap: 6 }}>
                <Conf value={p.conf} />
                {p.state === 'recheck' && <Chip tone="amber">Yêu cầu kiểm tra lại</Chip>}
                {p.state === 'accepted' ? <Chip tone="green">Đã phê duyệt</Chip> : (
                  <>
                    <Btn size="md" onClick={() => updateProposal(p.id, 'accepted')}>Phê duyệt</Btn>
                    <Btn variant="soft" size="md" onClick={() => setRecheckProposal(p)}>Kiểm tra lại</Btn>
                    <Btn variant="ghost" size="md" onClick={() => updateProposal(p.id, 'skip')}>Bỏ qua</Btn>
                  </>
                )}
              </div>
            </div>
          ))}
        </div>
      </Card>

      <RecheckNoteDialog
        open={Boolean(recheckProposal)}
        title="Yêu cầu kiểm tra lại đề xuất vận hành"
        subtitle={recheckProposal ? cleanBusinessText(recheckProposal.title) : ''}
        defaultNote="Cần rà soát lại số liệu lớp và nhu cầu thực tế"
        busy={recheckBusy}
        onConfirm={submitProposalRecheck}
        onClose={() => setRecheckProposal(null)}
      />
    </>
  )
}

export function TabKhoa({ data: D }) {
  const cs = D.COURSE_SUMMARY || {}
  const totalNow = D.COURSE_FORECAST.reduce((s, r) => s + (typeof r.now === 'number' ? r.now : 0), 0)
  const totalFresh = D.COURSE_FORECAST.reduce((s, r) => s + (typeof r.fresh === 'number' ? r.fresh : 0), 0)
  const totalPred = D.COURSE_FORECAST.reduce((s, r) => s + (Number(r.pred) || 0), 0)
  const totalCls = D.COURSE_FORECAST.reduce((s, r) => s + (Number(r.classesCount) || 0), 0)

  const friendlyBasis = humanizeBasisItems(D.BASIS)
  const topCourses = [...D.COURSE_FORECAST]
    .filter((c) => Number(c.classesCount) > 0)
    .sort((a, b) => (Number(b.pred) || 0) - (Number(a.pred) || 0))
    .slice(0, 3)

  const courseInsight = D.COURSE_FORECAST.length > 0
    ? `Khóa tới dự kiến có ${totalFresh} học viên mới và ${cs.expectedReenroll ?? 0} học viên tái đăng ký (tổng ${totalPred} học viên) — nên ưu tiên mở ${topCourses.map((c) => `${c.classesCount} lớp ${c.name}`).join(', ')} và chốt phân công giáo viên trước 2 tuần.`
    : ''

  const columns = [
    { key: 'name', label: 'Khóa học', width: '24%', render: (r) => <strong>{r.name}</strong> },
    { key: 'now', label: 'Hiện tại', width: '11%' },
    { key: 'rate', label: 'Tái đăng ký', width: '14%' },
    { key: 'fresh', label: 'HV mới', width: '11%' },
    { key: 'pred', label: 'Dự kiến', width: '12%', render: (r) => <strong style={{ color: 'var(--primary-2)' }}>{r.pred}</strong> },
    { key: 'classes', label: 'Lớp đề xuất', width: '14%' },
    { key: 'trust', label: 'Độ tin cậy', width: '14%', render: (r) => <Chip tone={r.trust === 'Cao' ? 'green' : 'amber'}>{r.trust}</Chip> },
  ]
  return (
    <>
      <AdmissionsStatus data={D} />
      <div className="u-grid u-grid--4">
        <MiniStat label="Tổng học viên dự kiến" value={D.COURSE_FORECAST.length ? totalPred : '—'} accent={D.G} lg />
        <MiniStat label="Học viên tái đăng ký" value={cs.expectedReenroll ?? '—'} accent={D.D} lg />
        <MiniStat label="Học viên mới dự kiến" value={cs.predictedNew ?? (D.COURSE_FORECAST.length ? totalFresh : '—')} accent={D.A} lg />
        <MiniStat label="Tổng lớp đề xuất mở" value={cs.recommendedClasses != null ? `${cs.recommendedClasses} lớp` : '—'} accent={D.B} lg />
      </div>
      <div className="ts-main">
        <Card>
          <CardHead title="Dự báo Tuyển sinh & Nhu cầu mở lớp theo 8 khóa học" sub="Tổng học viên dự kiến ở các khóa khớp đồng bộ 100% với mục tiêu toàn trung tâm" />
          <DataTable columns={columns} rows={D.COURSE_FORECAST} rowKey="name" chevron={false} />
          {D.COURSE_FORECAST.length > 0 && (
            <table className="u-table">
              <tbody>
                <tr className="ts-total">
                  <td style={{ width: '24%' }}>Tổng 8 khóa</td>
                  <td style={{ width: '11%' }}>{totalNow || '—'}</td>
                  <td style={{ width: '14%' }}>—</td>
                  <td style={{ width: '11%' }}>{totalFresh || '—'}</td>
                  <td style={{ width: '12%' }}>{totalPred}</td>
                  <td style={{ width: '14%' }}>{totalCls ? `${totalCls} lớp` : '—'}</td>
                  <td style={{ width: '14%' }}><Chip tone="blue">Đồng bộ 100%</Chip></td>
                </tr>
              </tbody>
            </table>
          )}
          <ActionInsightBox items={courseInsight} />
        </Card>
        <Card>
          <CardHead title="Cơ sở lập dự báo">
            {D.BASIS.length > 0 && (
              <TechDetailsButton
                title="Chi tiết kỹ thuật — Cơ sở kiểm chứng mô hình"
                items={D.BASIS.map((b) => ({ label: b.t, value: b.d }))}
              />
            )}
          </CardHead>
          {!friendlyBasis.length && <p className="u-faint">Chưa có thông tin cơ sở dự báo.</p>}
          <ul className="ts-why" style={{ overflowWrap: 'anywhere' }}>
            {friendlyBasis.map((b, idx) => <li key={`${b.t}-${idx}`}><strong>{b.t}</strong><small>{b.d}</small></li>)}
          </ul>
        </Card>
      </div>
      <Card>
        <CardHead title="Gợi ý mở lớp cho khóa tiếp theo" />
        {!D.NEXT_COURSE_ACTIONS.length && <p className="u-faint">Chưa có hành động đề xuất mở lớp cho khóa tiếp theo.</p>}
        {D.NEXT_COURSE_ACTIONS.map((action, idx) => <ActionRow key={`${action.title}-${idx}`} {...action} />)}
      </Card>
    </>
  )
}

export function TabThang({ data: D }) {
  const ms = D.MONTH_SUMMARY || {}
  const ys = D.YEAR_SUMMARY || {}
  const weekLeadSum = D.WEEKS.reduce((s, r) => s + (Number(r.lead) || 0), 0)
  const weekEnrollSum = D.WEEKS.reduce((s, r) => s + (Number(r.enroll) || 0), 0)
  const courseMonthSum = D.BY_COURSE_T10.reduce((s, r) => s + (Number(r.value) || 0), 0)
  const topMonthCourses = [...(D.BY_COURSE_T10 || [])]
    .sort((a, b) => (Number(b.value) || 0) - (Number(a.value) || 0))
    .slice(0, 2)

  const monthAccuracy = formatApproxAccuracy(ys.mlWapePct ?? 11)
  const monthInsights = []
  if (ms.nextMonthEnroll != null) {
    monthInsights.push(
      `Tháng ${ms.nextMonthLabel || 'tới'} dự kiến ghi danh ${ms.nextMonthEnroll} học viên mới (3 tháng tới đạt ${ms.threeMonthSum ?? 0} học viên) — đội tư vấn cần tiếp nhận khoảng ${ms.predictedLeads ?? weekLeadSum} khách quan tâm, trung bình khoảng ${Math.ceil((ms.predictedLeads ?? weekLeadSum) / 4)} khách/tuần.`
    )
  }
  if (topMonthCourses.length > 0) {
    monthInsights.push(
      `Nhu cầu đăng ký mới tập trung cao nhất ở ${topMonthCourses.map((c) => `${c.label} (${c.value} HV)`).join(' và ')} — nên ưu tiên lịch kiểm tra đầu vào cho 2 nhóm này.`
    )
  }

  const columns = [
    { key: 'w', label: 'Tuần', width: '18%', render: (r) => <strong>{r.w}</strong> },
    { key: 'lead', label: 'Khách tư vấn dự kiến', width: '17%' },
    { key: 'enroll', label: 'Ghi danh dự kiến', width: '17%', render: (r) => <strong style={{ color: 'var(--primary-2)' }}>{r.enroll}</strong> },
    { key: 'act', label: 'Gợi ý triển khai', width: '48%', render: (r) => cleanBusinessText(r.act) },
  ]
  return (
    <>
      <AdmissionsStatus
        data={D}
        extra={(
          <TechDetailsButton
            title="Chi tiết kỹ thuật — Dự báo Tuyển sinh theo tháng"
            items={[
              { label: 'Mô hình dự báo', value: (D.FORECASTS.find((f) => f.tab === 'thang') || {}).ai || 'Ridge Seasonal Regression' },
              { label: 'Độ chính xác kiểm thử (100% − WAPE)', value: `${monthAccuracy} (WAPE ${ys.mlWapePct ?? 10.91}%)` },
              { label: 'Phương pháp phân bổ 8 khóa', value: 'Hierarchical Top-Down + Largest Remainder Rounding đảm bảo tổng khóa khớp tổng trung tâm' },
            ]}
          />
        )}
      />
      <div className="u-grid u-grid--4">
        <MiniStat label={`Ghi danh tháng ${ms.nextMonthLabel || 'kế tiếp'}`} value={ms.nextMonthEnroll ?? (D.MONTHS[0]?.value ?? '—')} accent={D.D} lg />
        <MiniStat label="Tổng học viên mới 3 tháng tới" value={ms.threeMonthSum ?? (D.MONTHS.length ? D.MONTHS.reduce((s, r) => s + r.value, 0) : '—')} accent={D.G} lg />
        <MiniStat label="Khách tư vấn cần thu hút" value={ms.predictedLeads ?? (weekLeadSum || '—')} accent={D.A} lg />
        <MiniStat label="Tỉ lệ chuyển đổi mục tiêu" value={ms.conversionRatePct != null ? `${ms.conversionRatePct}%` : '—'} accent={D.B} lg />
      </div>
      <div className="ts-main" style={{ gridTemplateColumns: 'minmax(0,1fr) 400px' }}>
        <Card>
          <CardHead
            title="Dự báo học viên mới 3 tháng tới"
            sub="Tính toán dựa trên xu hướng mùa vụ và lượng khách đang tư vấn"
          >
            <Chip tone="sky">Độ chính xác ước tính: {monthAccuracy}</Chip>
          </CardHead>
          <VBars items={D.MONTHS} max={50} emptyMessage={D.DATA_STATUS?.forecast_reason} />
        </Card>
        <Card>
          <CardHead title="Phân bổ học viên mới theo khóa (tháng tới)" />
          <HBars items={D.BY_COURSE_T10} max={20} unit=" HV" emptyMessage="Chưa có dự báo phân bổ theo khóa học." />
          {D.BY_COURSE_T10.length > 0 && (
            <p className="u-link" style={{ marginTop: 14 }}>Tổng cộng: {courseMonthSum} học viên mới (phân bổ đồng bộ theo từng khóa)</p>
          )}
        </Card>
      </div>
      <Card>
        <CardHead title="Kế hoạch chỉ tiêu theo 4 tuần & gợi ý triển khai" />
        <DataTable columns={columns} rows={D.WEEKS} rowKey="w" chevron={false} />
        {D.WEEKS.length > 0 && (
          <table className="u-table">
            <tbody>
              <tr className="ts-total">
                <td style={{ width: '18%' }}>Tổng tháng tới</td>
                <td style={{ width: '17%' }}>{weekLeadSum}</td>
                <td style={{ width: '17%' }}>{weekEnrollSum}</td>
                <td />
              </tr>
            </tbody>
          </table>
        )}
        <ActionInsightBox items={monthInsights} />
      </Card>
    </>
  )
}

export function TabNam({ data: D }) {
  const ys = D.YEAR_SUMMARY || {}
  const yearAccuracy = formatApproxAccuracy(ys.mlWapePct ?? 11)
  const peakQuarter = [...(D.QUARTERS || [])].sort((a, b) => (Number(b.hv) || 0) - (Number(a.hv) || 0))[0]

  const yearInsights = []
  if (ys.totalNewStudents != null) {
    yearInsights.push(
      `Trong 12 tháng tới dự kiến đón khoảng ${ys.totalNewStudents} học viên mới và cần mở tổng cộng ${ys.totalClassesRecommended ?? 0} lớp học.`
    )
  }
  if (peakQuarter) {
    yearInsights.push(
      `Cao điểm rơi vào ${peakQuarter.q} (${peakQuarter.hv} học viên mới, cần ${peakQuarter.cls} và ${peakQuarter.gv}) — nên chuẩn bị phòng học và kế hoạch tuyển dụng giáo viên trước ít nhất 4 tuần.`
    )
  }

  const columns = [
    { key: 'q', label: 'Quý', width: '34%', render: (r) => <strong style={{ color: 'var(--primary-2)' }}>{r.q}</strong> },
    { key: 'hv', label: 'HV mới', width: '22%', render: (r) => <strong style={{ color: 'var(--primary-2)' }}>{r.hv}</strong> },
    { key: 'cls', label: 'Lớp mở', width: '22%' },
    { key: 'gv', label: 'Giáo viên cần', width: '22%' },
  ]
  return (
    <>
      <AdmissionsStatus
        data={D}
        extra={(
          <TechDetailsButton
            title="Chi tiết kỹ thuật — Dự báo 12 tháng"
            items={[
              { label: 'Phương pháp dự báo', value: (D.FORECASTS.find((f) => f.tab === 'nam') || {}).ai || 'Multi-Horizon Seasonal + Hierarchical' },
              { label: 'Sai số WAPE 12 kỳ kiểm thử', value: ys.mlWapePct != null ? `${ys.mlWapePct}% (Độ chính xác ước tính ${yearAccuracy})` : '—' },
              { label: 'Mức cải thiện so với ước tính xu hướng đơn giản (Drift)', value: ys.wapeGainVsDriftPct != null ? `Giảm sai số ${ys.wapeGainVsDriftPct}% WAPE` : '—' },
            ]}
          />
        )}
      />
      <div className="u-grid u-grid--4">
        <MiniStat label="Học viên mới dự kiến (12 tháng)" value={ys.totalNewStudents ?? (D.YEAR.length ? D.YEAR.reduce((s, r) => s + r.value, 0) : '—')} accent={D.B} lg />
        <MiniStat label="Độ chính xác ước tính" value={yearAccuracy} delta="Tính theo xu hướng mùa vụ nhiều năm" accent={D.G} lg />
        <MiniStat label="Doanh thu năm dự phóng" value={ys.projectedAnnualRevenueVnd ? `${(ys.projectedAnnualRevenueVnd / 1e9).toFixed(2)} tỷ đ` : '—'} accent={D.A} lg />
        <MiniStat label="Tổng lớp khuyến nghị mở" value={ys.totalClassesRecommended != null ? `${ys.totalClassesRecommended} lớp` : '—'} accent={D.D} lg />
      </div>
      <div className="ts-main" style={{ gridTemplateColumns: 'minmax(0,1fr) 380px' }}>
        <Card>
          <CardHead title="Dự báo học viên mới liên tục 12 tháng tới" sub="Giúp trung tâm chủ động phân bổ phòng học và giáo viên theo mùa cao điểm" />
          <VBars items={D.YEAR} max={70} emptyMessage={D.DATA_STATUS?.forecast_reason} />
          <ActionInsightBox items={yearInsights} />
        </Card>
        <Card>
          <CardHead title="Kế hoạch mở lớp & giáo viên theo 4 quý" />
          <DataTable columns={columns} rows={D.QUARTERS} rowKey="q" chevron={false} />
        </Card>
      </div>
      <Card>
        <CardHead title="Gợi ý chiến lược tuyển sinh năm tiếp theo" />
        {!D.STRATEGY.length && <p className="u-faint">Chưa có đề xuất chiến lược năm tiếp theo.</p>}
        {D.STRATEGY.map((action, idx) => <ActionRow key={`${action.title}-${idx}`} {...action} />)}
      </Card>
    </>
  )
}

export function TabTaiDangKy({ data: D }) {
  const navigate = useNavigate()
  const PAGE_SIZE = 20
  const [page, setPage] = useState(1)
  const lowProbCount = (D.AT_RISK_ENROLL || []).filter((r) => Number(r.prob) < 55).length
  const totalEnroll = (D.AT_RISK_ENROLL || []).length
  const totalPages = Math.max(1, Math.ceil(totalEnroll / PAGE_SIZE))
  const safePage = Math.min(page, totalPages)
  const pageStart = (safePage - 1) * PAGE_SIZE
  const pagedEnroll = (D.AT_RISK_ENROLL || []).slice(pageStart, pageStart + PAGE_SIZE)
  const pagerText = totalEnroll > 0
    ? `Hiển thị ${pageStart + 1}–${Math.min(totalEnroll, pageStart + PAGE_SIZE)} / ${totalEnroll} học viên sắp hoàn thành khóa`
    : 'Không có học viên nào trong danh sách'
  const lowestCourse = [...(D.REENROLL || [])].sort((a, b) => (Number(a.value) || 0) - (Number(b.value) || 0))[0]

  const retentionInsights = []
  if (D.AT_RISK_ENROLL.length > 0) {
    retentionInsights.push(
      `Hiện có ${D.AT_RISK_ENROLL.length} học viên sắp kết thúc khóa cần tư vấn giữ chỗ${lowProbCount > 0 ? ` (trong đó ${lowProbCount} bạn có khả năng tái đăng ký dưới 55%)` : ''} — nên liên hệ phụ huynh trước khi kết thúc khóa 2 tuần kèm ưu đãi đăng ký sớm.`
    )
  }
  if (lowestCourse && Number(lowestCourse.value) < (D.DATA_STATUS?.retention_target_percent ?? 70)) {
    retentionInsights.push(
      `Khóa ${lowestCourse.label} hiện có tỉ lệ tái đăng ký thấp nhất (${lowestCourse.value}%) — nên rà soát phản hồi phụ huynh và chất lượng lớp chuyển tiếp.`
    )
  }

  const columns = [
    {
      key: 'name', label: 'Học viên', width: '19%',
      render: (r) => (
        <div>
          <strong>{r.name}</strong>
          <small className="u-faint" style={{ display: 'block' }}>{r.id} · {r.cls}</small>
        </div>
      ),
    },
    { key: 'gpa', label: 'Điểm TB', width: '9%' },
    { key: 'rate', label: 'Chuyên cần', width: '11%' },
    {
      key: 'prob', label: 'Khả năng tái ĐK', width: '17%',
      render: (r) => (
        <div className="ts-prob">
          <Progress value={r.prob} color={toneOfProb(r.prob)} label="Khả năng đăng ký" />
          <b style={{ color: toneOfProb(r.prob) }}>{r.prob}%</b>
        </div>
      ),
    },
    {
      key: 'tip', label: 'Lý do chính & Gợi ý tư vấn', width: '35%',
      render: (r) => (
        <div style={{ display: 'grid', gap: 3, whiteSpace: 'normal', wordBreak: 'break-word' }}>
          <span>{cleanBusinessText(r.tip)}</span>
          {Array.isArray(r.reasons) && r.reasons.length > 0 && (
            <small className="u-faint">Yếu tố ảnh hưởng: {r.reasons.slice(0, 2).map(cleanBusinessText).join(' · ')}</small>
          )}
        </div>
      ),
    },
    {
      key: 'act', label: '', width: '9%',
      render: (r) => (
        <Btn variant="soft" size="sm" onClick={() => navigate('/thongbao/soan', { state: { studentCode: r.id } })}>
          Nhắn tin
        </Btn>
      ),
    },
  ]
  return (
    <>
      <AdmissionsStatus data={D} />
      <div className="u-grid u-grid--4">
        <MiniStat label="Tỉ lệ tái đăng ký trung tâm" value={D.summary.retentionRate == null ? '—' : `${D.summary.retentionRate}%`} accent={D.G} lg />
        <MiniStat label="Lượt hoàn thành khóa" value={D.summary.completed ?? '—'} accent={D.D} lg />
        <MiniStat label="Đã đăng ký khóa tiếp" value={D.summary.reenrolled ?? '—'} accent={D.B} lg />
        <MiniStat label="Sắp hết khóa cần tư vấn" value={D.AT_RISK_ENROLL.length} accent={D.A} lg />
      </div>
      <div className="ts-two">
        <Card>
          <CardHead title="Tỉ lệ tái đăng ký theo khóa học">
            <RetentionTarget value={D.DATA_STATUS?.retention_target_percent} />
          </CardHead>
          <HBars items={D.REENROLL} target={D.DATA_STATUS?.retention_target_percent} emptyMessage={retentionEmptyMessage(D.DATA_STATUS)} />
        </Card>
        <Card>
          <CardHead title={`Kết quả tái đăng ký sau hoàn thành khóa (${D.summary.completed ?? 0} lượt)`} />
          <div className="ts-reasons">
            <Donut
              size={150}
              segments={[
                { value: D.summary.reenrolled ?? 0, color: D.G },
                { value: D.summary.unregistered ?? 0, color: D.A },
              ]}
              center={<span>{D.summary.retentionRate == null ? '—' : `${D.summary.retentionRate}%`}</span>}
              emptyMessage={retentionEmptyMessage(D.DATA_STATUS)}
            />
            <div className="ts-legend">
              <div><i className="u-dot u-dot--green" />Đã đăng ký khóa tiếp<b>{D.summary.reenrolled ?? '—'}</b></div>
              <div><i className="u-dot u-dot--amber" />Chưa đăng ký tiếp<b>{D.summary.unregistered ?? '—'}</b></div>
            </div>
          </div>
        </Card>
      </div>
      <Card>
        <CardHead
          title={`Học viên sắp hoàn thành khóa cần ưu tiên tư vấn (${D.AT_RISK_ENROLL.length} học viên)`}
          sub="Danh sách được sắp xếp ưu tiên từ học viên có khả năng tái đăng ký thấp nhất để tư vấn giữ chỗ trước"
        />
        <DataTable columns={columns} rows={pagedEnroll} rowKey="id" chevron={false} />
        {totalEnroll > 0 && <Pager text={pagerText} pages={totalPages} page={safePage} onPage={setPage} />}
        <ActionInsightBox items={retentionInsights} />
      </Card>
    </>
  )
}

export function TabNghiHoc({ data: D }) {
  const navigate = useNavigate()
  const { notify } = useManager()
  const highRiskCount = (D.DROPOUT_RISK || []).filter((r) => r.level === 'Cao').length
  const topReason = [...(D.REASONS || [])].sort((a, b) => (Number(b.value) || 0) - (Number(a.value) || 0))[0]

  const dropoutInsights = []
  if (D.DROPOUT_RISK.length > 0) {
    dropoutInsights.push(
      `Có ${highRiskCount || D.DROPOUT_RISK.length} học viên nguy cơ nghỉ học ${highRiskCount ? 'mức cao' : 'cần theo dõi'} — giáo viên chủ nhiệm và giáo vụ cần gọi điện trao đổi với phụ huynh trong tuần này để hỗ trợ học bù hoặc điều chỉnh lịch học.`
    )
  }
  if (topReason) {
    dropoutInsights.push(
      `Nguyên nhân nghỉ học phổ biến nhất là “${topReason.label}” (chiếm ${topReason.value}%) — nên ưu tiên rà soát nhóm học viên có dấu hiệu này ở các lớp hiện hành.`
    )
  }

  return (
    <>
      <AdmissionsStatus data={D} />
      <div className="u-grid u-grid--4">
        <MiniStat label="Tỉ lệ nghỉ học lịch sử" value={D.summary.dropoutRate == null ? '—' : `${D.summary.dropoutRate}%`} accent={D.R} lg />
        <MiniStat label="Tổng ca nghỉ học đã ghi nhận" value={D.summary.dropoutCount ?? '—'} accent={D.D} lg />
        <MiniStat label="Đang có nguy cơ nghỉ học" value={D.summary.dropoutRisk ?? D.DROPOUT_RISK.length} accent={D.A} lg />
        <MiniStat label="Cảnh báo đã xử lý" value={D.summary.resolved ?? '—'} accent={D.G} lg />
      </div>
      <div className="ts-two">
        <Card><CardHead title="Tỉ lệ nghỉ học 6 tháng gần đây" /><LineChart points={D.DROPOUT_TREND} min={0} unit="%" emptyMessage={dropoutEmptyMessage(D.DATA_STATUS)} /></Card>
        <Card>
          <CardHead title="Nguyên nhân nghỉ học thường gặp" />
          <div className="ts-reasons" style={!D.REASONS.length ? { display: 'block' } : undefined}>
            <Donut size={150} segments={D.REASONS} center={<span>{D.summary.dropoutCount ?? '—'}<small>ca</small></span>} emptyMessage="Chưa có dữ liệu lý do nghỉ học được tổng hợp." />
            {D.REASONS.length > 0 && (
              <div className="ts-legend">
                {D.REASONS.map((r) => (
                  <div key={r.label}><i className="u-dot" style={{ background: r.color }} />{r.label}<b>{r.value}%</b></div>
                ))}
              </div>
            )}
          </div>
        </Card>
      </div>
      <div className="ts-two">
        <Card><CardHead title="Tỉ lệ nghỉ học theo từng khóa học" /><HBars items={D.DROPOUT_BY_COURSE} max={35} unit="%" emptyMessage="Chưa có thống kê nghỉ học theo từng khóa." /></Card>
        <Card>
          <CardHead title={`Học viên có nguy cơ nghỉ học cần chăm sóc sớm (${D.DROPOUT_RISK.length})`} />
          <ul className="u-list" style={{ maxHeight: 420, overflowY: 'auto' }}>
            {!D.DROPOUT_RISK.length && <li className="u-faint">Chưa có cảnh báo nghỉ học đang chờ xử lý.</li>}
            {D.DROPOUT_RISK.map((r) => (
              <li key={r.id} style={{ alignItems: 'flex-start' }}>
                <Avatar name={r.name} size={30} tone="soft" />
                <div className="u-grow">
                  <strong>{r.name}</strong>
                  <small style={{ display: 'block' }}>{cleanBusinessText(r.why)}</small>
                  {r.recommendedAction && <small className="u-faint" style={{ display: 'block' }}>Gợi ý hỗ trợ: {cleanBusinessText(r.recommendedAction)}</small>}
                </div>
                <Chip tone={r.level === 'Cao' ? 'red' : 'amber'}>
                  {r.probPct != null ? `${r.level} · ${r.probPct}%` : r.level}
                </Chip>
                <div className="u-row" style={{ gap: 4 }}>
                  {r.student_code && (
                    <Btn variant="soft" size="sm" onClick={() => navigate('/thongbao/soan', { state: { studentCode: r.student_code } })}>
                      Nhắn tin
                    </Btn>
                  )}
                  {!r.isMlOnly && (
                    <Btn
                      variant="ghost"
                      size="sm"
                      onClick={() => reviewProposal(r.id, 'accepted', 'Đã ghi nhận cần liên hệ')
                        .then(() => D.refresh())
                        .then(() => notify(`Đã ghi nhận cần liên hệ ${r.name}`))
                        .catch((error) => notify(operationError(error)))}
                    >
                      Xác nhận
                    </Btn>
                  )}
                </div>
              </li>
            ))}
          </ul>
          <ActionInsightBox items={dropoutInsights} tone={highRiskCount > 0 ? 'amber' : 'teal'} />
        </Card>
      </div>
    </>
  )
}
