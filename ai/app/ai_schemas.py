# filepath: app/ai_schemas.py
"""Pydantic schemas for AI01 (Tuition Analytics & Forecast) and AI03 (Financial Analytics & Forecast) APIs."""
from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field, field_validator


# ==============================================================================
# 1. AI01: TUITION ANALYTICS & RISK SCHEMAS (tags=["Tuition Analytics & Forecast"])
# ==============================================================================

class TuitionRiskRequest(BaseModel):
    """Input payload to evaluate the late-payment risk of a student for the next cycle."""

    student_id: str = Field(..., min_length=1, description="Mã học sinh (bắt buộc)")
    has_sibling: bool = Field(default=False, description="Có anh/chị/em ruột đang cùng theo học hay không")
    absent_sessions_prev: int = Field(
        ...,
        ge=0,
        le=8,
        description="Số buổi vắng trong chu kỳ 8 buổi gần nhất",
    )
    days_since_enrollment: int = Field(
        default=90,
        ge=0,
        description="Số ngày tính từ thời điểm học sinh bắt đầu đăng ký học",
    )
    enrollment_month: int = Field(
        default=6,
        ge=1,
        le=12,
        description="Tháng nhập học (1 - 12)",
    )
    level_group: Literal["Kindy", "Kid", "Teen"] = Field(
        default="Kid",
        description="Nhóm cấp độ của học sinh",
    )
    prev_cycle_status_1: Literal["PAID", "PENDING", "OVERDUE"] = Field(
        default="PAID",
        description="Trạng thái đóng học phí kỳ trước đó 2 tháng (t7_status)",
    )
    prev_cycle_status_2: Literal["PAID", "PENDING", "OVERDUE"] = Field(
        ...,
        description="Trạng thái đóng học phí kỳ gần nhất (t8_status)",
    )
    has_deduction: bool = Field(
        default=False,
        description="Kỳ này học sinh có được áp dụng giảm trừ nào không",
    )

    @field_validator("student_id")
    @classmethod
    def validate_student_id_not_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("student_id must not be blank")
        return cleaned


class InterventionItem(BaseModel):
    """Counterfactual What-If intervention and simulated risk reduction."""

    intervention: str = Field(description="Hành động can thiệp cụ thể được đề xuất")
    parameter_change: str = Field(description="Biến hành vi thay đổi trong mô phỏng What-If")
    original_risk_pct: float = Field(description="Xác suất rủi ro gốc trước can thiệp (%)")
    simulated_risk_pct: float = Field(description="Xác suất rủi ro dự kiến sau khi áp dụng giải pháp (%)")
    risk_reduction_pct: float = Field(description="Mức giảm rủi ro tuyệt đối theo điểm phần trăm (%)")
    relative_reduction_pct: float = Field(description="Tỷ lệ giảm rủi ro tương đối so với ban đầu (%)")


class TuitionRiskResponse(BaseModel):
    """Output prediction of student's tuition late-payment risk."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    student_id: str | None = Field(default=None, description="Mã định danh học sinh được đánh giá")
    overdue_probability: float = Field(ge=0.0, le=1.0, description="Xác suất học sinh rơi vào nợ quá hạn")
    risk_level: Literal["LOW", "MEDIUM", "HIGH"] = Field(description="Phân loại mức độ rủi ro")
    is_overdue_predicted: bool = Field(description="Dự đoán có nợ quá hạn hay không")
    recommended_action: str = Field(description="Khuyến nghị xử lý dành cho Manager")
    model_version: str = Field(default="2.0.0", description="Phiên bản artifact mô hình AI01 đang sử dụng")
    shap_reasons: list[str] = Field(
        default_factory=list,
        description="Danh sách các yếu tố tác động chính giải thích kết quả dự báo (SHAP / Rule)",
    )
    recommended_interventions: list[InterventionItem] = Field(
        default_factory=list,
        description="Danh sách giải pháp mô phỏng What-If Counterfactual và mức % rủi ro giảm được nếu áp dụng",
    )


class TuitionRiskBatchRequest(BaseModel):
    """Input payload to evaluate late-payment risk for a batch of students in a single internal call."""

    items: list[TuitionRiskRequest] = Field(
        ...,
        min_length=1,
        max_length=500,
        description="Danh sách hồ sơ học viên cần chấm điểm rủi ro trễ hạn hàng loạt",
    )


class TuitionRiskBatchResponse(BaseModel):
    """Batch output predictions of student tuition late-payment risk."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    total: int = Field(description="Tổng số học viên đã chấm điểm trong lô")
    results: list[TuitionRiskResponse] = Field(description="Kết quả dự báo rủi ro, SHAP và What-If cho từng học viên")


class TuitionOverviewResponse(BaseModel):
    """Overview statistics for tuition fee collection and debt."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    total_students: int = Field(default=387, description="Tổng số học sinh đang quản lý")
    paid_count: int = Field(default=329, description="Số lượng học sinh đã hoàn thành học phí")
    pending_count: int = Field(default=0, description="Số lượng học sinh đang chờ xác minh giao dịch")
    overdue_count: int = Field(default=58, description="Số lượng học sinh quá hạn đóng học phí")
    overdue_rate_pct: float = Field(default=15.0, description="Tỷ lệ học sinh nợ quá hạn (%)")
    collection_rate_pct: float = Field(default=85.0, description="Tỷ lệ thu hồi học phí (%)")
    total_receivable_vnd: int = Field(default=387_000_000, description="Tổng học phí dự kiến phải thu (VNĐ)")
    actual_collected_vnd: int = Field(default=329_000_000, description="Tổng học phí thực thu đã ghi nhận (VNĐ)")
    pending_amount_vnd: int = Field(default=0, description="Tổng học phí đang chờ đối soát/xác minh (VNĐ)")
    total_debt_vnd: int = Field(default=58_000_000, description="Tổng công nợ học phí chưa thu hồi (VNĐ)")
    reporting_cycle: str = Field(default="Chu kỳ 8 buổi (Tháng 9/2026)", description="Kỳ báo cáo")


class DebtAlertItem(BaseModel):
    """Information for a student with overdue tuition debt."""

    student_id: str = Field(description="Mã định danh học sinh")
    student_name: str = Field(description="Họ và tên học sinh")
    class_name: str = Field(description="Tên lớp học")
    level_group: Literal["Kindy", "Kid", "Teen"] = Field(description="Cấp độ học sinh")
    overdue_sessions: int = Field(description="Số buổi quá hạn đóng học phí (>= 4 buổi)")
    debt_amount_vnd: int = Field(description="Số tiền học phí còn nợ (VNĐ)")
    days_overdue: int = Field(description="Số ngày quá hạn")
    parent_phone: str = Field(description="Số điện thoại phụ huynh")
    alert_severity: Literal["WARNING", "DANGER", "CRITICAL"] = Field(description="Mức độ cảnh báo")
    recommended_action: str = Field(description="Biện pháp xử lý khuyến nghị cho Manager")


class TuitionDebtAlertsResponse(BaseModel):
    """Response payload containing list of overdue student alerts."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    total_alerts: int = Field(description="Tổng số cảnh báo nợ quá hạn")
    alerts: list[DebtAlertItem] = Field(description="Danh sách chi tiết học sinh nợ học phí quá hạn")


class TuitionCalculateRequest(BaseModel):
    """Input payload to calculate payable tuition for a student."""

    level_group: Literal["Kindy", "Kid", "Teen"] = Field(
        default="Kid",
        description="Cấp độ của học sinh (Kindy: 900.000đ, Kid: 1.000.000đ, Teen: 1.200.000đ)",
    )
    has_sibling: bool = Field(
        default=False,
        description="Học sinh có anh/chị/em ruột đang học tại trung tâm (giảm 10% học phí)",
    )
    absent_sessions_prev: int = Field(
        default=0,
        ge=0,
        le=8,
        description="Số buổi vắng trong chu kỳ 8 buổi trước đó (vắng > 4 buổi sẽ được trừ phí)",
    )
    centre_cancelled_sessions: int = Field(
        default=0,
        ge=0,
        le=8,
        description="Số buổi trung tâm chủ động nghỉ/nghỉ lễ trong kỳ hiện tại (trừ 125.000đ/buổi)",
    )
    additional_deduction: int = Field(
        default=0,
        ge=0,
        description="Các khoản giảm trừ khác nếu có (học bổng, voucher, hỗ trợ đặc biệt)",
    )
    prior_carry_over_vnd: int = Field(
        default=0,
        ge=0,
        description="Số dư giảm trừ được chuyển từ chu kỳ trước sang (VNĐ)",
    )
    deduction_reference_id: str | None = Field(
        default=None,
        description="Mã định danh đợt giảm trừ (dùng để chống áp dụng trùng lặp giữa các chu kỳ)",
    )
    applied_deduction_ids: list[str] = Field(
        default_factory=list,
        description="Danh sách các mã giảm trừ đã từng được áp dụng trước đó để hệ thống tự động chặn tính trùng",
    )


class TuitionCalculateResponse(BaseModel):
    """Output payable tuition calculation breakdown."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    level_group: Literal["Kindy", "Kid", "Teen"] = Field(description="Cấp độ học sinh")
    base_fee_vnd: int = Field(description="Học phí gốc theo cấp độ")
    sibling_discount_vnd: int = Field(description="Khoản giảm trừ anh chị em (10%)")
    cycle_base_fee_vnd: int = Field(description="Học phí cơ bản sau chiết khấu anh chị em")
    absent_deduction_vnd: int = Field(description="Khoản giảm trừ do vắng học (>4 buổi)")
    absent_deduction_reason: str = Field(description="Giải trình trừ tiền vắng học")
    centre_cancelled_deduction_vnd: int = Field(description="Khoản trừ do trung tâm cho nghỉ lễ")
    additional_deduction_vnd: int = Field(description="Giảm trừ bổ sung")
    prior_carry_over_applied_vnd: int = Field(default=0, description="Số dư giảm trừ kỳ trước đã khấu trừ trong kỳ này (VNĐ)")
    total_deductions_vnd: int = Field(description="Tổng tất cả các khoản giảm trừ")
    final_payable_vnd: int = Field(description="Học phí thực tế cần thanh toán (Min: 0 VNĐ)")
    next_cycle_carry_over_vnd: int = Field(default=0, description="Khoản giảm trừ dư được chuyển sang chu kỳ tiếp theo (VNĐ)")
    double_count_prevented: bool = Field(default=False, description="True nếu hệ thống đã chặn áp dụng trùng mã giảm trừ")
    carry_over_note: str = Field(default="", description="Giải trình chuyển khoản giảm sang kỳ sau / chống tính trùng")


# ==============================================================================
# 2. AI03: FINANCIAL ANALYTICS & FORECAST SCHEMAS (tags=["Financial Analytics & Forecast"])
# ==============================================================================

class FinancialForecastResponse(BaseModel):
    """Output forecast of revenue, expenses, and cashflow risk for the upcoming month."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    forecast_month: str = Field(description="Tháng được dự báo (định dạng YYYY-MM)")
    predicted_revenue_vnd: float = Field(description="Doanh thu thực thu dự báo (VNĐ)")
    predicted_expenses_vnd: float = Field(description="Tổng chi phí ước tính (VNĐ)")
    predicted_net_income_vnd: float = Field(description="Chênh lệch thu - chi ước tính (VNĐ)")
    predicted_expense_ratio_pct: float = Field(description="Tỷ lệ Chi/Thu dự báo (%)")
    lower_bound_revenue_vnd: float | None = Field(default=None, description="Cận dưới khoảng dự báo doanh thu 80% (VNĐ)")
    upper_bound_revenue_vnd: float | None = Field(default=None, description="Cận trên khoảng dự báo doanh thu 80% (VNĐ)")
    risk_assessment: dict[str, Any] = Field(description="Đánh giá mức độ rủi ro (RED, YELLOW, GREEN)")
    model_name: str = Field(description="Tên mô hình được sử dụng theo No Free Lunch")
    model_version: str = Field(default="3.0.0", description="Phiên bản artifact mô hình dự báo tài chính AI03")
    data_months: int = Field(default=60, description="Số tháng dữ liệu tài chính lịch sử dùng huấn luyện")
    test_periods: int = Field(default=12, description="Số kỳ kiểm thử độc lập Walk-Forward")
    ml_beats_drift: bool = Field(default=True, description="Mô hình được chọn vượt qua phương pháp ngoại suy Drift")
    horizon: int = Field(default=1, ge=1, le=3, description="Số kỳ (tháng) dự báo dòng tiền tiếp theo (1 - 3)")
    horizon_forecasts: list[dict[str, Any]] = Field(
        default_factory=list,
        description="Danh sách dự báo dòng tiền đa kỳ (1..horizon tháng tiếp theo)",
    )
    risk_adjusted_revenue_vnd: float = Field(
        default=0.0,
        description="Doanh thu kỳ vọng sau khi trừ hao hụt nghỉ học (AI02) và dự phòng công nợ khó đòi (AI01) (VNĐ)",
    )
    cross_module_drivers: dict[str, Any] = Field(
        default_factory=dict,
        description="Chi tiết các biến liên thông thực tế từ AI01 (rủi ro nợ học phí) và AI02 (tuyển sinh mới, duy trì, nghỉ học)",
    )


class FinancialSummaryResponse(BaseModel):
    """Current financial KPI summary separating verified revenue vs pending verification."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    period: str = Field(default="2026-09", description="Kỳ tài chính báo cáo")
    total_revenue_vnd: int = Field(default=500_000_000, description="Tổng thu thực tế đã xác minh trong kỳ (VNĐ)")
    verified_revenue_vnd: int = Field(default=500_000_000, description="Doanh thu đã xác minh thanh toán (VNĐ)")
    pending_verification_revenue_vnd: int = Field(default=0, description="Khoản thu đang chờ kế toán/Manager xác minh (VNĐ)")
    overdue_debt_vnd: int = Field(default=50_000_000, description="Công nợ quá hạn thực tế chưa thanh toán (VNĐ)")
    total_expenses_vnd: int = Field(default=300_000_000, description="Tổng chi trong kỳ (VNĐ)")
    net_income_vnd: int = Field(default=200_000_000, description="Lợi nhuận ròng trên doanh thu đã xác minh (VNĐ)")
    debt_amount_vnd: int = Field(default=50_000_000, description="Tổng công nợ chưa xác nhận thu (Chờ xác minh + Quá hạn, VNĐ)")
    expense_to_revenue_ratio_pct: float = Field(default=60.0, description="Tỷ lệ Chi/Thu (%)")
    financial_health_score: float = Field(default=85.0, description="Điểm sức khỏe tài chính (0 - 100)")
    financial_status: str = Field(default="AN TOÀN", description="Trạng thái tài chính tổng quan (AN TOÀN / CẢNH BÁO / NGUY HIỂM)")


class FinancialTrendItem(BaseModel):
    """Monthly financial metrics for charts and trend tracking."""

    month: str = Field(description="Tháng theo dõi (YYYY-MM)")
    revenue_vnd: int = Field(description="Doanh thu thực thu (VNĐ)")
    expenses_vnd: int = Field(description="Tổng chi phí thực tế (VNĐ)")
    net_income_vnd: int = Field(description="Lợi nhuận ròng (VNĐ)")
    expense_ratio_pct: float = Field(description="Tỷ lệ Chi/Thu (%)")
    student_count: int = Field(description="Tổng số học sinh đang hoạt động")


class FinancialTrendsResponse(BaseModel):
    """Financial historical trends over the last 6 months for chart visualization."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    months_count: int = Field(default=6, description="Số tháng thống kê")
    trends: list[FinancialTrendItem] = Field(description="Danh sách dữ liệu thu/chi 6 tháng gần nhất")


class RiskWarningItem(BaseModel):
    """Itemized financial risk alert or anomaly warning."""

    alert_id: str = Field(description="Mã định danh cảnh báo")
    category: str = Field(description="Khoản mục tài chính liên quan (Marketing, Nhân sự, Mặt bằng, Công nợ)")
    level: Literal["INFO", "LOW", "MEDIUM", "HIGH", "CRITICAL"] = Field(description="Mức độ nghiêm trọng của cảnh báo")
    message: str = Field(description="Nội dung cảnh báo chi tiết")
    impact_metric: str = Field(description="Chỉ số hoặc giá trị vượt ngưỡng an toàn")
    recommended_action: str = Field(description="Biện pháp đề xuất cho Ban Giám đốc")


class RiskWarningsResponse(BaseModel):
    """List of active financial risk warnings and budget overruns."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    total_warnings: int = Field(description="Tổng số lượng cảnh báo hiện hành")
    warnings: list[RiskWarningItem] = Field(description="Chi tiết các cảnh báo rủi ro tài chính")


# ==============================================================================
# 3. AI02 (EXTENDED): STUDENT RETENTION & RE-ENROLLMENT SCHEMAS
# ==============================================================================

class CourseRetentionItem(BaseModel):
    """Thống kê tỷ lệ hoàn thành khóa & tái đăng ký theo từng khóa học."""

    course_code: str = Field(description="Mã khóa học chuẩn (KINDY, KID_1..KID_4, TEEN_1..TEEN_3)")
    course_name: str = Field(description="Tên hiển thị của khóa học")
    level_group: str = Field(description="Nhóm trình độ (Kindy / Kid / Teen)")
    completed_count: int = Field(description="Tổng số lượt học viên đã hoàn thành khóa học trong lịch sử")
    reenrolled_count: int = Field(description="Số lượt học viên đã tái đăng ký lên khóa kế tiếp")
    retention_rate_pct: float = Field(description="Tỷ lệ duy trì / tái đăng ký của khóa học (%)")


class AtRiskReenrollItem(BaseModel):
    """Hồ sơ học viên sắp hoàn thành khóa cần ưu tiên tư vấn tái đăng ký."""

    student_id: str = Field(description="Mã học sinh")
    student_name: str = Field(description="Họ và tên học sinh")
    class_name: str = Field(description="Tên lớp đang theo học")
    course_name: str = Field(description="Tên khóa học sắp hoàn thành")
    gpa_score: float = Field(description="Điểm trung bình 4 kỹ năng hiện tại (thang 0.0 - 9.0)")
    attendance_rate_pct: float = Field(description="Tỷ lệ chuyên cần thực tế (%)")
    reenrollment_probability_pct: float = Field(description="Xác suất tái đăng ký dự báo từ mô hình ML (%)")
    priority_level: Literal["HIGH", "MEDIUM", "LOW"] = Field(description="Mức độ ưu tiên cần tư vấn giữ chân (HIGH / MEDIUM / LOW)")
    reasons: list[str] = Field(description="Các yếu tố chính tác động lên xác suất tái đăng ký (SHAP)")
    recommended_action: str = Field(description="Gợi ý kịch bản tư vấn cụ thể cho giáo vụ / tư vấn viên")


class RetentionOverviewResponse(BaseModel):
    """Tổng quan phân tích tỷ lệ duy trì & danh sách học viên cần tư vấn tái đăng ký (AI02)."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    model_name: str = Field(description="Tên thuật toán ML đang sử dụng")
    model_version: str = Field(default="1.0.0", description="Phiên bản artifact mô hình duy trì học viên")
    test_roc_auc: float = Field(description="Chỉ số ROC-AUC kiểm thử ngoài mẫu theo thời gian")
    completed_students: int = Field(description="Tổng số hồ sơ hoàn thành khóa trong lịch sử")
    reenrolled_students: int = Field(description="Tổng số hồ sơ tái đăng ký khóa tiếp theo")
    unregistered_students: int = Field(description="Số hồ sơ không tái đăng ký sau khi hoàn thành khóa")
    overall_retention_rate_pct: float = Field(description="Tỷ lệ duy trì học viên toàn trung tâm (%)")
    target_retention_rate_pct: float = Field(default=70.0, description="Chỉ tiêu tỷ lệ duy trì mục tiêu của trung tâm (%)")
    by_course: list[CourseRetentionItem] = Field(description="Phân rã tỷ lệ duy trì theo từng khóa học (8 khóa)")
    completing_students_ranked: list[AtRiskReenrollItem] = Field(description="Danh sách học viên sắp kết thúc khóa xếp theo mức ưu tiên cần chăm sóc")


class RetentionPredictRequest(BaseModel):
    """Dữ liệu đầu vào dự báo xác suất tái đăng ký cho một học viên cụ thể (AI02)."""

    student_id: str = Field(..., min_length=1, description="Mã định danh học sinh (VD: HS010)")
    attendance_rate: float = Field(..., ge=0.0, le=1.0, description="Tỷ lệ chuyên cần trong khóa hiện tại (từ 0.0 đến 1.0, VD: 0.92 tương ứng 92%)")
    gpa_score: float = Field(..., ge=0.0, le=9.0, description="Điểm trung bình 4 kỹ năng hiện tại (thang điểm chuẩn 0.0 - 9.0)")
    score_delta: float = Field(default=0.0, ge=-5.0, le=5.0, description="Mức thay đổi điểm cuối khóa so với đầu khóa (từ -5.0 đến +5.0)")
    tuition_late_count: int = Field(default=0, ge=0, le=10, description="Số chu kỳ từng đóng học phí trễ hạn trước đó (0 - 10)")
    has_sibling: bool = Field(default=False, description="Có anh/chị/em ruột đang học cùng tại trung tâm hay không")
    prior_courses_completed: int = Field(default=1, ge=0, le=20, description="Số khóa học đã hoàn thành trước khóa hiện tại")
    tenure_months: int = Field(default=6, ge=1, le=120, description="Tổng số tháng gắn bó tại trung tâm (1 - 120 tháng)")
    parent_engagement_score: float = Field(default=0.75, ge=0.0, le=1.0, description="Điểm mức độ tương tác của phụ huynh với giáo viên/Zalo (0.0 - 1.0)")
    level_group: Literal["Kindy", "Kid", "Teen"] = Field(default="Kid", description="Nhóm cấp độ hiện tại của học viên (Kindy / Kid / Teen)")
    homework_rate: float = Field(default=0.78, ge=0.0, le=1.0, description="Tỷ lệ hoàn thành bài tập về nhà trong khóa (tùy chọn, mặc định 0.78)")
    parent_satisfaction: float = Field(default=0.78, ge=0.0, le=1.0, description="Điểm khảo sát mức độ hài lòng của phụ huynh cuối khóa (tùy chọn, mặc định 0.78)")
    teacher_changed: bool = Field(default=False, description="Lớp có thay đổi giáo viên chủ nhiệm giữa khóa hay không (tùy chọn)")
    early_bird_offered: bool = Field(default=False, description="Học viên có được áp dụng gói ưu đãi chuyển khóa sớm hay không (tùy chọn)")


class RetentionPredictResponse(BaseModel):
    """Kết quả dự báo xác suất tái đăng ký và khuyến nghị tư vấn chuyển khóa (AI02)."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    student_id: str = Field(description="Mã định danh học sinh")
    reenrollment_probability_pct: float = Field(description="Xác suất học viên tái đăng ký khóa kế tiếp (%)")
    will_reenroll_predicted: bool = Field(description="Dự đoán học viên có tái đăng ký hay không (theo ngưỡng tối ưu Validation)")
    priority_level: Literal["HIGH", "MEDIUM", "LOW"] = Field(description="Mức ưu tiên cần tư vấn giữ chân (HIGH: nguy cơ rời cao, LOW: ổn định)")
    reasons: list[str] = Field(description="Các yếu tố giải thích cục bộ tác động mạnh nhất tới kết quả dự báo")
    recommended_action: str = Field(description="Khuyến nghị hành động cụ thể cho bộ phận giáo vụ / tư vấn")
    model_version: str = Field(default="1.0.0", description="Phiên bản artifact mô hình duy trì học viên")


# ==============================================================================
# 4. AI02 (EXTENDED): STUDENT DROPOUT EARLY-WARNING SCHEMAS
# ==============================================================================

class DropoutTrendItem(BaseModel):
    """Xu hướng biến động tỷ lệ nghỉ học theo từng tháng."""

    month: str = Field(description="Tháng quan sát (định dạng YYYY-MM)")
    total_students: int = Field(description="Tổng số hồ sơ học viên theo dõi trong tháng")
    dropped_count: int = Field(description="Số học viên nghỉ học giữa chừng trong tháng")
    dropout_rate_pct: float = Field(description="Tỷ lệ nghỉ học trong tháng (%)")


class DropoutReasonItem(BaseModel):
    """Thống kê phân bổ nguyên nhân nghỉ học lịch sử."""

    reason_code: str = Field(description="Mã nhóm nguyên nhân nghỉ học")
    reason_label: str = Field(description="Tên nhóm nguyên nhân nghỉ học bằng tiếng Việt")
    count: int = Field(description="Số lượng học viên nghỉ học thuộc nguyên nhân này")
    share_pct: float = Field(description="Tỷ trọng phần trăm trên tổng số ca nghỉ học (%)")


class CourseDropoutItem(BaseModel):
    """Thống kê tỷ lệ nghỉ học phân rã theo từng khóa học."""

    course_code: str = Field(description="Mã khóa học (KINDY, KID_1..KID_4, TEEN_1..TEEN_3)")
    course_name: str = Field(description="Tên khóa học")
    level_group: str = Field(description="Nhóm trình độ (Kindy / Kid / Teen)")
    total_observations: int = Field(description="Tổng số lượt hồ sơ theo dõi của khóa")
    dropped_count: int = Field(description="Số trường hợp nghỉ học thực tế của khóa")
    dropout_rate_pct: float = Field(description="Tỷ lệ nghỉ học của khóa (%)")


class DropoutRiskStudentItem(BaseModel):
    """Cảnh báo sớm học viên đang theo học có nguy cơ bỏ học cao."""

    student_id: str = Field(description="Mã học sinh")
    student_name: str = Field(description="Họ và tên học sinh")
    class_name: str = Field(description="Tên lớp đang học")
    course_name: str = Field(description="Tên khóa học hiện tại")
    dropout_probability_pct: float = Field(description="Xác suất nguy cơ nghỉ học dự báo (%)")
    risk_level: Literal["HIGH", "MEDIUM", "LOW"] = Field(description="Phân tầng mức độ rủi ro nghỉ học")
    why: str = Field(description="Tóm tắt các tín hiệu cảnh báo sớm dẫn tới nguy cơ nghỉ học")
    recommended_action: str = Field(description="Giải pháp can thiệp sớm khuyến nghị cho GVCN / Manager")


class DropoutOverviewResponse(BaseModel):
    """Tổng quan phân tích lịch sử nghỉ học & danh sách cảnh báo sớm học viên hiện hành (AI02)."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    model_name: str = Field(description="Tên mô hình Ensemble/ML đang sử dụng")
    model_version: str = Field(default="1.0.0", description="Phiên bản artifact mô hình cảnh báo nghỉ học")
    test_roc_auc: float = Field(description="Chỉ số ROC-AUC kiểm thử ngoài mẫu theo thời gian")
    historical_observations: int = Field(description="Tổng số hồ sơ quan sát lịch sử dùng huấn luyện & kiểm định")
    historical_dropped_count: int = Field(description="Tổng số ca nghỉ học thực tế trong lịch sử")
    historical_dropout_rate_pct: float = Field(description="Tỷ lệ nghỉ học lịch sử trung bình (%)")
    active_students_evaluated: int = Field(description="Tổng số học sinh đang học hiện hành được quét rủi ro")
    at_risk_count: int = Field(description="Số học sinh hiện hành đang vượt ngưỡng cảnh báo nguy cơ nghỉ học")
    recent_6m_trend: list[DropoutTrendItem] = Field(description="Xu hướng tỷ lệ nghỉ học 6 tháng gần nhất")
    dropout_by_course: list[CourseDropoutItem] = Field(description="Thống kê tỷ lệ nghỉ học theo 8 khóa học")
    dropout_reasons: list[DropoutReasonItem] = Field(description="Thống kê nguyên nhân nghỉ học phổ biến nhất")
    at_risk_students: list[DropoutRiskStudentItem] = Field(description="Danh sách học viên đang học có nguy cơ nghỉ học cần can thiệp ngay")


class DropoutPredictRequest(BaseModel):
    """Dữ liệu đầu vào dự báo nguy cơ nghỉ học sớm cho một học viên (AI02)."""

    student_id: str = Field(..., min_length=1, description="Mã định danh học sinh (VD: HS099)")
    attendance_rate_recent: float = Field(..., ge=0.0, le=1.0, description="Tỷ lệ chuyên cần chu kỳ gần nhất (từ 0.0 đến 1.0, VD: 0.55 tương ứng 55%)")
    attendance_delta: float = Field(default=0.0, ge=-1.0, le=1.0, description="Độ biến thiên tỷ lệ chuyên cần so với chu kỳ trước (-1.0 đến +1.0)")
    consecutive_absences: int = Field(default=0, ge=0, le=8, description="Số buổi vắng học liên tiếp gần nhất (0 - 8 buổi)")
    tuition_overdue_cycles: int = Field(default=0, ge=0, le=10, description="Số chu kỳ học phí đang trễ hạn/quá hạn (0 - 10)")
    gpa_recent: float = Field(..., ge=0.0, le=9.0, description="Điểm trung bình đánh giá kỹ năng gần nhất (thang điểm 0.0 - 9.0)")
    gpa_delta: float = Field(default=0.0, ge=-5.0, le=5.0, description="Mức thay đổi điểm số so với đầu khóa (-5.0 đến +5.0)")
    leave_requests_count: int = Field(default=0, ge=0, le=10, description="Số lần phụ huynh xin nghỉ phép / tạm bảo lưu trong khóa")
    has_sibling: bool = Field(default=False, description="Có anh/chị/em ruột đang theo học cùng tại trung tâm hay không")
    tenure_months: int = Field(default=6, ge=1, le=120, description="Số tháng học viên đã theo học tại trung tâm (1 - 120 tháng)")
    level_group: Literal["Kindy", "Kid", "Teen"] = Field(default="Kid", description="Nhóm cấp độ của học viên (Kindy / Kid / Teen)")


class DropoutPredictResponse(BaseModel):
    """Kết quả cảnh báo sớm nguy cơ nghỉ học kèm mô phỏng giải pháp What-If Counterfactual (AI02)."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    student_id: str = Field(description="Mã định danh học sinh")
    dropout_probability_pct: float = Field(description="Xác suất nguy cơ nghỉ học giữa chừng (%)")
    is_dropout_risk: bool = Field(description="Cờ cảnh báo vượt ngưỡng rủi ro nghỉ học")
    risk_level: Literal["HIGH", "MEDIUM", "LOW"] = Field(description="Mức độ rủi ro nghỉ học (HIGH / MEDIUM / LOW)")
    reasons: list[str] = Field(description="Danh sách lý do/tín hiệu cảnh báo sớm của học viên")
    recommended_action: str = Field(description="Khuyến nghị can thiệp dành cho giáo viên chủ nhiệm & giáo vụ")
    model_version: str = Field(default="1.0.0", description="Phiên bản artifact mô hình cảnh báo nghỉ học")
    recommended_interventions: list[InterventionItem] = Field(
        default_factory=list,
        description="Danh sách giải pháp mô phỏng What-If Counterfactual và mức % nguy cơ nghỉ học giảm được",
    )


# ==============================================================================
# 5. AI02+ MULTI-SCOPE COURSE / MONTH / YEAR & SYSTEM DIAGNOSTICS SCHEMAS
# ==============================================================================

class CourseForecastItem(BaseModel):
    """Dự báo nhu cầu học viên mới, học viên tái đăng ký và số lớp cần mở cho một khóa học."""

    course_id: int = Field(description="Mã số thứ tự khóa học (1 - 8)")
    course_code: str = Field(description="Mã khóa học chuẩn (KINDY, KID_1..KID_4, TEEN_1..TEEN_3)")
    course_name: str = Field(description="Tên khóa học")
    level_group: str = Field(description="Nhóm trình độ (Kindy / Kid / Teen)")
    current_students: int = Field(description="Số học viên hiện hành đang theo học khóa này")
    retention_rate_pct: float = Field(description="Tỷ lệ học viên cũ dự kiến tái đăng ký chuyển tiếp (%)")
    expected_reenroll_students: int = Field(description="Số lượng học viên tái đăng ký dự kiến")
    predicted_new_students_next_month: int = Field(description="Số học viên mới dự báo ghi danh trong tháng kế tiếp (đối soát khớp 100% tổng trung tâm)")
    predicted_new_students_next_course: int = Field(description="Tổng học viên mới dự báo trong chu kỳ khóa 3 tháng tới")
    predicted_total_students_next_course: int = Field(description="Tổng quy mô học viên dự kiến khóa tới (Tái đăng ký + Học viên mới)")
    recommended_classes: int = Field(description="Số lớp học khuyến nghị cần mở (định mức ~25 học viên/lớp)")
    confidence_pct: float = Field(description="Độ tin cậy thực nghiệm của dự báo khóa học (%)")
    trust_label: str = Field(description="Nhãn mức độ tin cậy (Cao / Trung bình)")


class MultiScopeForecastResponse(BaseModel):
    """Phản hồi dự báo tuyển sinh đa tầng: 8 khóa học, 4 tuần tháng tới, 12 tháng và 4 quý (AI02)."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    trained_at_utc: str = Field(description="Thời điểm huấn luyện artifact gần nhất (UTC ISO-8601)")
    data_months: int = Field(description="Tổng số tháng dữ liệu lịch sử dùng huấn luyện")
    test_periods: int = Field(description="Số kỳ kiểm thử độc lập Walk-Forward")
    ml_wape_pct: float = Field(description="Sai số WAPE ngoài mẫu của mô hình phân cấp Hierarchical Top-Down (%)")
    val_wape_pct: float | None = Field(default=None, description="Sai số WAPE trên tập Validation 12 tháng (%)")
    course_wape_3m_blocks_pct: float | None = Field(default=None, description="Sai số WAPE theo chu kỳ mở lớp 3 tháng/khóa (%)")
    noise_floor_wape_pct: float | None = Field(default=None, description="Ngưỡng nhiễu thống kê Poisson đơn luồng tham chiếu (%)")
    reconciliation_method: str | None = Field(default=None, description="Phương pháp điều phối phân cấp Hierarchical Top-Down đang áp dụng")
    drift_wape_pct: float = Field(description="Sai số WAPE của phương pháp ngoại suy tuyến tính Drift (%)")
    ml_beats_drift: bool = Field(description="Xác nhận mô hình ML vượt trội hoàn toàn so với Drift")
    course_forecasts: list[CourseForecastItem] = Field(description="Dự báo chi tiết cho từng khóa trong 8 khóa học")
    next_month_weekly_plan: list[dict[str, Any]] = Field(description="Kế hoạch phân bổ chỉ tiêu tuyển sinh theo 4 tuần của tháng kế tiếp")
    year_12m_forecast: list[dict[str, Any]] = Field(description="Dự báo số học viên mới liên tục trong 12 tháng tới")
    quarters_plan: list[dict[str, Any]] = Field(description="Kế hoạch mở lớp và bố trí giáo viên theo 4 quý tới")


class AiBasisItem(BaseModel):
    """Một tiêu chí kiểm chứng định lượng của hệ thống AI."""

    aspect: str = Field(description="Hạng mục kiểm chứng dữ liệu / thuật toán")
    status: Literal["READY", "VERIFIED"] = Field(description="Trạng thái xác nhận (READY / VERIFIED)")
    evidence: str = Field(description="Bằng chứng số liệu thực nghiệm chứng minh")


class AiDiagnosticsResponse(BaseModel):
    """Báo cáo chẩn đoán tổng thể độ sẵn sàng và căn cứ định lượng của 3 phân hệ AI01, AI02, AI03."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    completeness_pct: float = Field(default=100.0, description="Tỷ lệ hoàn thiện tổng thể các mô hình AI (%)")
    all_models_ready: bool = Field(default=True, description="Xác nhận toàn bộ các artifact mô hình đã nạp sẵn sàng")
    basis_items: list[AiBasisItem] = Field(description="Danh sách 6 căn cứ kiểm chứng dữ liệu & kiểm thử mô hình")
    models_summary: dict[str, Any] = Field(description="Tóm tắt tên chiến lược/thuật toán đang chạy của AI01, AI02, AI03")
    evaluation_transparency: dict[str, Any] = Field(
        default_factory=dict,
        description="Báo cáo minh bạch đa chỉ số (F1, PR-AUC, ROC-AUC, tỷ lệ lớp dương, Multi-Window Expanding CV & sai số phân cấp)",
    )


# ==============================================================================
# 6. POST-DEPLOYMENT PREDICTION LOGGING, RECONCILIATION & DRIFT MONITORING SCHEMAS
# ==============================================================================

class ManualActualOverrideItem(BaseModel):
    """Số liệu thực tế cập nhật thủ công để đối soát sai số dự báo kỳ trước."""

    service_code: Literal[
        "AI01_TUITION",
        "AI02_ENROLLMENT",
        "AI02_COURSES",
        "AI02_RETENTION",
        "AI02_DROPOUT",
        "AI03_FINANCIAL",
    ] = Field(description="Mã dịch vụ AI cần đối soát")
    target_period: str = Field(
        ...,
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
        description="Kỳ mục tiêu đối soát (YYYY-MM)",
    )
    entity_id: str = Field(default="CENTER", min_length=1, description="Mã thực thể (CENTER, mã khóa học hoặc mã học sinh)")
    actual_value: float = Field(description="Giá trị thực tế phát sinh (số lượng HS, doanh thu VNĐ hoặc nhãn thực tế 0/1)")


class AiReconcileRequest(BaseModel):
    """Yêu cầu đối soát kết quả dự báo đã lưu với dữ liệu thực tế từ Database hoặc payload bổ sung."""

    target_period: str | None = Field(
        default=None,
        pattern=r"^\d{4}-(0[1-9]|1[0-2])$",
        description="Lọc kỳ tháng cần đối soát (tùy chọn, để trống để đối soát toàn bộ kỳ đã có thực tế)",
    )
    service_code: str | None = Field(
        default=None,
        description="Lọc theo mã dịch vụ AI cụ thể (VD: AI02_ENROLLMENT, AI03_FINANCIAL)",
    )
    manual_actuals: list[ManualActualOverrideItem] = Field(
        default_factory=list,
        description="Danh sách số liệu thực tế truyền trực tiếp để kiểm thử/đối soát nóng",
    )


class AiServiceMonitoringItem(BaseModel):
    """Chỉ số sai số thực tế sau triển khai của từng mô hình AI."""

    service_code: str = Field(description="Mã phân hệ mô hình AI")
    prediction_type: str = Field(description="Loại dự báo (FORECAST hoặc CLASSIFICATION)")
    model_name: str = Field(description="Tên thuật toán đang vận hành")
    model_version: str = Field(description="Phiên bản artifact mô hình")
    total_logged: int = Field(description="Tổng số bản ghi dự báo đã lưu vết")
    reconciled_count: int = Field(description="Số bản ghi đã đối chiếu được với số liệu thực tế")
    pending_count: int = Field(description="Số bản ghi dự báo tương lai đang chờ thực tế phát sinh")
    live_wape_pct: float | None = Field(default=None, description="Sai số WAPE thực tế sau triển khai (%)")
    live_mae: float | None = Field(default=None, description="Sai số tuyệt đối trung bình thực tế (MAE)")
    live_f1: float | None = Field(default=None, description="Chỉ số F1-score thực tế sau triển khai")
    live_precision: float | None = Field(default=None, description="Độ chuẩn xác Precision thực tế sau triển khai")
    drift_status: str = Field(description="Trạng thái ổn định của mô hình (HEALTHY / DRIFT_DETECTED / ACCURACY_DEGRADATION / INSUFFICIENT_ACTUALS)")


class AiDriftAlertItem(BaseModel):
    """Cảnh báo trôi mô hình (Model Drift), suy giảm độ chính xác hoặc dữ liệu cũ (DATA_STALE)."""

    code: str = Field(description="Mã cảnh báo (MODEL_DRIFT, ACCURACY_DEGRADATION, DATA_STALE)")
    severity: Literal["INFO", "WARNING", "HIGH", "CRITICAL"] = Field(description="Mức độ nghiêm trọng")
    service_code: str = Field(description="Phân hệ bị ảnh hưởng")
    message: str = Field(description="Nội dung chi tiết sai số vượt ngưỡng")
    recommended_action: str = Field(description="Hành động khắc phục khuyến nghị")


class AiMonthlyErrorItem(BaseModel):
    """Lịch sử sai số dự báo theo từng tháng sau triển khai."""

    period: str = Field(description="Tháng đối soát (YYYY-MM)")
    service_code: str = Field(description="Mã phân hệ mô hình AI")
    sample_count: int = Field(description="Số điểm dự báo đã đối soát trong tháng")
    predicted_sum: float = Field(description="Tổng giá trị dự báo trong kỳ")
    actual_sum: float = Field(description="Tổng giá trị thực tế phát sinh trong kỳ")
    live_wape_pct: float | None = Field(default=None, description="Sai số WAPE thực tế của kỳ (%)")


class AiReconcileResponse(BaseModel):
    """Kết quả đối soát dự báo với số liệu thực tế (Ground-Truth Reconciliation)."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    reconciled_at_utc: str = Field(description="Thời điểm hoàn tất đối soát (UTC ISO-8601)")
    filter_period: str | None = Field(default=None, description="Bộ lọc kỳ tháng đã áp dụng")
    filter_service: str | None = Field(default=None, description="Bộ lọc phân hệ đã áp dụng")
    matched_and_updated_count: int = Field(description="Số bản ghi dự báo vừa khớp nối và cập nhật sai số thực tế")
    total_evaluated_rows: int = Field(description="Tổng số bản ghi dự báo được quét đối soát")
    live_metrics_by_service: list[AiServiceMonitoringItem] = Field(description="Bảng sai số thực tế sau đối soát theo từng mô hình")
    drift_alerts: list[AiDriftAlertItem] = Field(description="Danh sách cảnh báo trôi mô hình phát hiện được")
    retrain_recommended: bool = Field(description="Cờ khuyến nghị kích hoạt huấn luyện lại (retrain_all.py)")


class AiMonitoringResponse(BaseModel):
    """Báo cáo giám sát vận hành, lịch sử sai số dự báo thực tế và cảnh báo Model Drift."""

    status: str = Field(default="success", description="Trạng thái phản hồi API (success)")
    generated_at_utc: str = Field(description="Thời điểm xuất báo cáo giám sát (UTC ISO-8601)")
    overall_health: Literal["HEALTHY", "WARNING", "DEGRADED"] = Field(description="Trạng thái sức khỏe tổng thể của hệ thống mô hình")
    retrain_recommended: bool = Field(description="Đề xuất chạy lại retrain_all.py khi sai số vượt ngưỡng hoặc dữ liệu cũ")
    retrain_command: str = Field(default="python scripts/retrain_all.py", description="Lệnh chuẩn để huấn luyện lại toàn bộ hệ thống")
    retrain_reasons: list[str] = Field(default_factory=list, description="Danh sách nguyên nhân kích hoạt đề xuất retrain")
    storage_backend: str = Field(description="Cơ chế lưu trữ kép bảng log dự đoán (SQL Server + SQLite fallback)")
    services_monitoring: list[AiServiceMonitoringItem] = Field(description="Chỉ số Live WAPE / Live F1 của từng dịch vụ AI")
    monthly_error_history: list[AiMonthlyErrorItem] = Field(description="Chuỗi thời gian sai số dự báo theo từng tháng")
    drift_alerts: list[AiDriftAlertItem] = Field(description="Danh sách cảnh báo DATA_STALE / MODEL_DRIFT / ACCURACY_DEGRADATION")
    operational_telemetry: dict[str, Any] = Field(
        default_factory=dict,
        description="Số liệu giám sát vận hành HTTP thời gian thực (tổng request, tỷ lệ lỗi 4xx/5xx, HTTP 429, độ trễ trung bình ms)",
    )
