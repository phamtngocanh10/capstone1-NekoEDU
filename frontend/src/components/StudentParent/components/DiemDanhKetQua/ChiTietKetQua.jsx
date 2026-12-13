import { useState } from 'react';
import { useParams } from 'react-router-dom';
import {
  Award,
  BookOpen,
  CheckCircle2,
  Download,
  MessageSquareQuote,
  TrendingUp,
} from 'lucide-react';
import { BackLink, Btn, Card, Chip } from '../../../../common/ui/index';
import { useStudentParent } from '../../layout/NguCanhHocVien';
import { FileAttachment, SectionHeader, EmptyState } from '../shared/DungChung';
import { formatDate, downloadPdfReport, getCourseName } from '../shared/tienIch';
import { presentResult } from '../shared/ketQuaHienThi';
import '../../styles/hoc-tap.css';
import { useLanguage as useUiLanguage } from "../../../../i18n/LanguageContext";


function getScoreRatio(score, maxScore = 10) {
  const cap = Number(maxScore) > 0 ? Number(maxScore) : 10;
  return Math.max(0, Math.min(cap, score)) / cap;
}

function SkillsChart({ skills, maxScore = 10 }) {
  const { t: uiT } = useUiLanguage()

  const cap = Number(maxScore) > 0 ? Number(maxScore) : 10;
  const ticks = cap === 9 ? [0, 3, 6, 9] : [0, 2.5, 5, 7.5, cap];
  return (
    <>
      <SectionHeader title={uiT("Điểm theo kỹ năng")}>
        <div className="sp-skill-legend">
          <span>
            <i />{uiT("Bạn")}</span>
          <span>
            <i className="is-average" />{uiT("Trung bình lớp")}</span>
        </div>
      </SectionHeader>
      <div className="sp-result-skills">
        {skills.map((skill) => (
          <div className="sp-result-skill" key={skill.ten}>
            <div>
              <strong>{uiT(skill.ten)}</strong>
              <span>
                <b>{Number(skill.diem).toFixed(1)}</b>
                <small>{uiT("TB lớp")}{' '}{Number(skill.trungBinhLop).toFixed(1)}</small>
              </span>
            </div>
            <div
              className="sp-result-skill__track"
              role="img"
              aria-label={uiT("{0}: {1}/{2}, trung bình lớp {3}/{4}", undefined, { "0": uiT(skill.ten), "1": skill.diem, "2": cap, "3": skill.trungBinhLop, "4": cap })}
            >
              <span
                className="sp-result-skill__average"
                style={{ width: `${getScoreRatio(skill.trungBinhLop, cap) * 100}%` }}
              />
              <span
                className="sp-result-skill__personal"
                style={{ width: `${getScoreRatio(skill.diem, cap) * 100}%` }}
              />
            </div>
          </div>
        ))}
      </div>
      <div className="sp-skill-scale" aria-hidden="true">
        {ticks.map((tick) => (
          <span key={tick}>{tick}</span>
        ))}
      </div>
    </>
  );
}

function ProgressChart({ results }) {
  const { t: uiT } = useUiLanguage()

  const width = 320;
  const height = 180;
  const padding = 28;
  const baselineY = height - padding;
  const plotHeight = height - padding * 2;

  function getPointY(percent) {
    return baselineY - Math.max(0, Math.min(100, percent)) / 100 * plotHeight;
  }

  const points = results.map((result, index) => ({
    x:
      results.length === 1
        ? width / 2
        : padding + (index / (results.length - 1)) * (width - padding * 2),
    y: getPointY(result.diemTong / result.thangDiem * 100),
    ketQua: result,
  }));
  const polylinePoints = points.map((point) => `${point.x},${point.y}`).join(' ');

  return (
    <figure className="sp-result-trend">
      <svg
        viewBox={`0 0 ${width} ${height + 12}`}
        role="img"
        aria-label={uiT("Tiến bộ điểm tổng: {0}", undefined, { "0": results.map((result) => `${formatDate(result.ngay)}, ${result.diemTong}/${result.thangDiem}`).join('; ') })}
      >
        {[0, 50, 100].map((tick) => {
          const y = getPointY(tick);
          return (
            <g key={tick}>
              <line
                x1={padding}
                x2={width - padding}
                y1={y}
                y2={y}
                className="sp-result-trend__grid"
              />
              <text x={5} y={y + 4}>
                {tick}%
              </text>
            </g>
          );
        })}
        {points.length > 1 && (
          <polygon
            points={`${points[0].x},${baselineY} ${polylinePoints} ${points.at(-1).x},${baselineY}`}
            className="sp-result-trend__area"
          />
        )}
        <polyline points={polylinePoints} className="sp-result-trend__line" />
        {points.map(({ x, y, ketQua: result }) => (
          <g key={result.ma}>
            <circle cx={x} cy={y} r={4} className="sp-result-trend__point" />
            <text x={x} y={y - 12} textAnchor="middle" className="sp-result-trend__score">
              {Number(result.diemTong).toFixed(1)}
            </text>
            <text x={x} y={height} textAnchor="middle">
              {formatDate(result.ngay, { year: undefined })}
            </text>
          </g>
        ))}
      </svg>
      <figcaption>{uiT("Tỉ lệ điểm tối đa (%) · Các bài kiểm tra đến ngày đang xem")}</figcaption>
    </figure>
  );
}

export default function ResultDetails() {
  const { t: uiT } = useUiLanguage()

  const { maKetQua: resultId } = useParams();
  const { data, student } = useStudentParent();
  const [error, setError] = useState('');
  const recordedResult = data.ketQua.find(
    (resultItem) => resultItem.ma === resultId && resultItem.maHocVien === student.ma
  );
  const result = recordedResult ? presentResult(recordedResult) : null;

  if (!result)
    return (
      <div className="sp-page">
        <BackLink to="/student/ketqua">{uiT("Điểm danh & Kết quả")}</BackLink>
        <EmptyState
          title={uiT("Không tìm thấy kết quả học tập")}
          description={uiT("Bài kiểm tra này không thuộc học viên {0} đang được chọn.", undefined, { "0": student.ten })}
        >
          <Btn variant="soft" to="/student/ketqua">{uiT("Xem kết quả của học viên")}</Btn>
        </EmptyState>
      </div>
    );

  const courseDetails = data.khoaHoc.find((course) => course.ma === result.maKhoa);
  const resultHistory = data.ketQua
    .filter(
      (resultItem) =>
        resultItem.maHocVien === student.ma &&
        resultItem.maKhoa === result.maKhoa &&
        resultItem.ngay <= result.ngay
    )
    .sort((previous, next) => previous.ngay.localeCompare(next.ngay));
  const attachment = data.taiLieu.find(
    (file) => file.ma === result.maTaiLieu && file.maKhoa === result.maKhoa
  );

  function downloadResultReport() {
    try {
      downloadPdfReport(`phieu-diem-${student.maSo}-${result.ma}.pdf`, result.tieuDe, [
        'NEKO EDU — PHIẾU ĐIỂM',
        `Học viên: ${student.ten} (${student.maSo})`,
        `Khóa học: ${getCourseName(data, result.maKhoa)}`,
        `Ngày kiểm tra: ${formatDate(result.ngay)}`,
        `Điểm đạt: ${Number(result.diemTong).toFixed(1)}/${result.thangDiem}`,
        ...result.kyNang.map(
          (skill) =>
            `${skill.ten}: ${Number(skill.diem).toFixed(1)}/${result.thangDiem || 10} | Trung bình lớp ${Number(skill.trungBinhLop).toFixed(1)}`
        ),
        `Nhận xét của giảng viên: ${result.nhanXet}`,
        ...result.goiY.map((suggestion) => `Gợi ý: ${suggestion}`),
      ]);
      setError('');
    } catch (downloadError) {
      setError(downloadError.message || 'Chưa tải được phiếu điểm.');
    }
  }

  return (
    <div className="sp-page sp-study-page">
      <BackLink to="/student/ketqua">{uiT("Điểm danh & Kết quả")}</BackLink>
      <Card className="sp-result-hero">
        <div className="sp-stack">
          <Chip tone="green" icon={CheckCircle2}>{uiT("Đã công bố")}</Chip>
          <h2>{result.tieuDe}</h2>
          <p>
            {formatDate(result.ngay)} · {getCourseName(data, result.maKhoa)}
          </p>
          <span className="sp-study-meta">
            <Award size={15} />
            {student.ten} · {courseDetails?.giangVien}
          </span>
        </div>
        <div className="sp-result-total">
          <span>{uiT("Điểm đạt")}</span>
          <strong>
            {Number(result.diemTong).toFixed(1)}
            <small>/ {result.thangDiem}</small>
          </strong>
        </div>
        <Btn icon={Download} variant="soft" onClick={downloadResultReport}>{uiT("Tải phiếu điểm (PDF)")}</Btn>
      </Card>
      {error && (
        <p className="sp-error" role="alert">
          {uiT(error)}
        </p>
      )}

      <div className="sp-result-detail-grid">
        <Card className="sp-stack">
          {result.kyNang.length > 0 && <SkillsChart skills={result.kyNang} maxScore={result.thangDiem} />}
          <SectionHeader title={uiT("Nhận xét")} />
          <div className="sp-teacher-comment">
            <MessageSquareQuote size={23} />
            <p>{result.nhanXet || uiT("Chưa có nhận xét chi tiết.")}</p>
            <small>
              {courseDetails?.giangVien} · {formatDate(result.ngay)}
            </small>
          </div>
          {attachment && (
            <div className="sp-stack">
              <SectionHeader title={uiT("Tệp đính kèm (1)")} />
              <FileAttachment file={attachment} />
            </div>
          )}
        </Card>
        <aside className="sp-stack">
          <Card>
            <SectionHeader title={uiT("Tiến bộ điểm tổng")}>
              <TrendingUp size={17} />
            </SectionHeader>
            <ProgressChart results={resultHistory} />
          </Card>
          {result.goiY.length > 0 && <Card className="sp-stack">
            <SectionHeader title={uiT("Gợi ý luyện tập")} />
            <ul className="sp-result-suggestions">
              {result.goiY.map((suggestion) => (
                <li key={suggestion}>
                  <CheckCircle2 size={17} />
                  <span>{suggestion}</span>
                </li>
              ))}
            </ul>
            <Btn variant="soft" icon={BookOpen} to={`/student/tailieu?khoa=${result.maKhoa}`}>{uiT("Xem tài liệu gợi ý")}</Btn>
          </Card>}
        </aside>
      </div>
    </div>
  );
}
