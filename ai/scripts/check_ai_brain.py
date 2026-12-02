# filepath: scripts/check_ai_brain.py
"""Script khám nghiệm 'não bộ' mô hình AI01: trích xuất và trực quan hóa Feature Importance."""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np
from sklearn.pipeline import Pipeline


# Đường dẫn tương đối hoặc tuyệt đối tới mô hình
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_MODEL_PATH = PROJECT_ROOT / "models" / "tuition_risk_model.pkl"

# Danh sách feature mặc định của AI01 nếu file pkl không lưu kèm tên feature
FALLBACK_AI01_FEATURES = [
    "has_sibling_num",
    "t7_status_code",
    "t8_status_code",
    "has_t9_deduction",
    "absent_rate_prev",
    "days_since_enrollment",
    "enrollment_month",
    "level_group_code",
]

# Từ điển giải thích ý nghĩa kinh doanh của từng feature
FEATURE_DESCRIPTIONS = {
    "days_since_enrollment": "Số ngày nhập học (Thâm niên học sinh)",
    "has_sibling_num": "Có anh/chị/em ruột cùng theo học",
    "t7_status_code": "Lịch sử đóng học phí kỳ T-2 (2 tháng trước)",
    "t8_status_code": "Lịch sử đóng học phí kỳ T-1 (Kỳ liền kề)",
    "enrollment_month": "Tháng đăng ký nhập học trong năm",
    "level_group_code": "Cấp độ học sinh (Kindy / Kid / Teen)",
    "has_t9_deduction": "Được hưởng giảm trừ học phí kỳ này",
    "is_centre_cancel_deduction": "Giảm trừ do trung tâm hủy buổi / nghỉ lễ",
    "is_student_absent_deduction": "Giảm trừ do học sinh vắng > 4 buổi",
    "absent_rate_prev": "Tỷ lệ số buổi vắng trong chu kỳ trước",
    "absent_sessions_prev": "Số buổi vắng học trong chu kỳ trước",
    "has_debt_history": "Tiền sử nợ đọng học phí quá khứ",
    "sibling_payment_risk_flag": "Anh/chị/em cùng phụ huynh từng chậm đóng phí",
    "paid_streak_2m": "Số chu kỳ đóng đúng hạn liên tiếp (2 kỳ gần nhất)",
    "tenure_x_absent": "Tương tác thâm niên & tỷ lệ buổi vắng",
    "loyal_pending_guard": "Chốt chặn bảo vệ HS gắn bó đang chờ đối soát PENDING",
    "sudden_absence_spike": "Đột biến số buổi vắng trên nền học sinh ổn định",
}


def extract_core_estimator(raw_loaded: Any) -> tuple[Any, list[str] | None, dict[str, Any]]:
    """Phân tách và trích xuất estimator chính, feature_names và metadata từ đối tượng load về."""
    metadata: dict[str, Any] = {}
    feature_names: list[str] | None = None
    target_estimator = raw_loaded

    # Trường hợp 1: File pkl lưu dạng dictionary artifact
    if isinstance(raw_loaded, dict):
        metadata = raw_loaded
        feature_names = raw_loaded.get("feature_names")
        target_estimator = (
            raw_loaded.get("classifier")
            or raw_loaded.get("model")
            or raw_loaded.get("estimator")
        )
        if target_estimator is None:
            raise ValueError("Không tìm thấy mô hình bên trong dictionary artifact (thiếu key 'classifier'/'model').")

    # Trường hợp 2: Mô hình là Pipeline của Scikit-Learn
    if isinstance(target_estimator, Pipeline):
        print("🔍 [Cấu trúc]: Phát hiện mô hình được đóng gói trong 'sklearn.pipeline.Pipeline'.")
        # Tìm step chứa classifier có feature_importances_
        core_model = None
        for step_name, step_obj in target_estimator.named_steps.items():
            if hasattr(step_obj, "feature_importances_"):
                core_model = step_obj
                print(f"   -> Đã trích xuất step '{step_name}': {type(step_obj).__name__}")
                break
        if core_model is None:
            # Fallback lấy step cuối cùng
            core_model = target_estimator.steps[-1][1]
            print(f"   -> Lấy step cuối cùng của Pipeline: {type(core_model).__name__}")
        target_estimator = core_model
    else:
        print(f"🔍 [Cấu trúc]: Mô hình là một Estimator độc lập: {type(target_estimator).__name__}")

    return target_estimator, feature_names, metadata


def render_ascii_bar(pct: float, max_bar_len: int = 24) -> str:
    """Tạo thanh bar trực quan theo tỷ lệ phần trăm."""
    filled_len = int(round((pct / 100.0) * max_bar_len * 2.5))  # co giãn trực quan
    filled_len = max(1, min(filled_len, max_bar_len))
    return "█" * filled_len + "░" * (max_bar_len - filled_len)


def inspect_ai_brain(model_path: Path = DEFAULT_MODEL_PATH) -> None:
    """Hàm chính thực hiện khám nghiệm feature importances của mô hình."""
    print("\n" + "=" * 88)
    print("🧠 BÁO CÁO KHÁM NGHIỆM NÃO BỘ MÔ HÌNH AI01 (TUITION LATE-PAYMENT RISK)")
    print("=" * 88)

    # 1. Kiểm tra tồn tại file
    if not model_path.exists():
        # Thử tìm tương đối nếu chạy từ thư mục khác
        alt_path = Path("models") / "tuition_risk_model.pkl"
        if alt_path.exists():
            model_path = alt_path
        else:
            print(f"❌ LỖI: Không tìm thấy file mô hình tại '{model_path}'.")
            sys.exit(1)

    print(f"📁 Tệp mô hình   : {model_path.resolve()}")

    # 2. Load file pkl
    try:
        raw_loaded = joblib.load(model_path)
    except Exception as exc:
        print(f"❌ LỖI: Không thể load file .pkl: {exc}")
        sys.exit(1)

    # 3. Trích xuất Estimator chính
    estimator, feature_names_from_artifact, metadata = extract_core_estimator(raw_loaded)

    if metadata.get("artifact_version"):
        print(f"🏷️  Phiên bản    : v{metadata.get('artifact_version')} | Huấn luyện lúc: {metadata.get('trained_at_utc', 'N/A')}")
    if metadata.get("selected_model_name"):
        print(f"🏆 Mô hình chọn : {metadata.get('selected_model_name')}")

    # 4. Trích xuất feature_importances_ (hỗ trợ Estimator trực tiếp, CalibratedClassifierCV, StackingClassifier & linear_shap_weights)
    meta_fi = (metadata.get("metrics") or {}).get("feature_importances")
    linear_w = metadata.get("linear_shap_weights")
    importances: np.ndarray | None = None

    if hasattr(estimator, "feature_importances_"):
        importances = np.asarray(estimator.feature_importances_, dtype=float)
    elif hasattr(estimator, "calibrated_classifiers_") and estimator.calibrated_classifiers_:
        fold_fis: list[np.ndarray] = []
        for cc in estimator.calibrated_classifiers_:
            base_est = cc.estimator
            if hasattr(base_est, "feature_importances_"):
                fold_fis.append(np.asarray(base_est.feature_importances_, dtype=float))
            elif hasattr(base_est, "estimators_"):
                sub_fis = [
                    np.asarray(sub.feature_importances_, dtype=float)
                    for sub in base_est.estimators_
                    if hasattr(sub, "feature_importances_")
                ]
                if sub_fis:
                    fold_fis.append(np.mean(sub_fis, axis=0))
        if fold_fis:
            importances = np.mean(fold_fis, axis=0)
            print(f"   -> Đã tổng hợp trung bình feature_importances_ qua {len(fold_fis)} fold hiệu chỉnh.")

    if importances is None and isinstance(meta_fi, dict) and meta_fi:
        feature_names_from_artifact = list(meta_fi.keys())
        importances = np.asarray(list(meta_fi.values()), dtype=float)
    elif importances is None and isinstance(linear_w, list) and linear_w:
        importances = np.abs(np.asarray(linear_w, dtype=float))
        print("   -> Sử dụng độ lớn trọng số định hướng chuẩn hóa (|linear_shap_weights|) từ artifact.")

    if importances is None:
        print(f"⚠️  CẢNH BÁO: Mô hình {type(estimator).__name__} không có thuộc tính 'feature_importances_'.")
        if hasattr(estimator, "coef_"):
            print("   -> Mô hình có hệ số hồi quy (coef_).")
        return

    n_features = len(importances)

    # 5. Xác định danh sách tên đặc trưng
    features: list[str] = []
    if feature_names_from_artifact and len(feature_names_from_artifact) == n_features:
        features = list(feature_names_from_artifact)
        print("📋 Danh sách cột: Lấy trực tiếp từ metadata lưu trong file .pkl.")
    elif hasattr(estimator, "feature_names_in_") and len(estimator.feature_names_in_) == n_features:
        features = list(estimator.feature_names_in_)
        print("📋 Danh sách cột: Lấy từ thuộc tính `feature_names_in_` của estimator.")
    elif len(FALLBACK_AI01_FEATURES) == n_features:
        features = list(FALLBACK_AI01_FEATURES)
        print("📋 Danh sách cột: Khớp thành công với danh mục Feature chuẩn của AI01.")
    else:
        features = [f"feature_{i}" for i in range(n_features)]
        print(f"📋 Danh sách cột: Tạo tự động ({n_features} features).")

    # 6. Sắp xếp từ cao xuống thấp
    importance_pct = (importances / np.sum(importances)) * 100.0
    sorted_indices = np.argsort(importances)[::-1]

    # In bảng kết quả
    print("\n" + "-" * 88)
    print(f"{'HẠNG':<6} {'TỶ TRỌNG':<11} {'TRỰC QUAN HÓA':<26} {'TÊN ĐẶC TRƯNG (FEATURE)':<24} {'Ý NGHĨA KINH DOANH'}")
    print("-" * 88)

    for rank, idx in enumerate(sorted_indices, start=1):
        feat_name = features[idx]
        pct = float(importance_pct[idx])
        bar = render_ascii_bar(pct, max_bar_len=20)
        desc = FEATURE_DESCRIPTIONS.get(feat_name, "Đặc trưng đầu vào mô hình")
        print(f"#{rank:<4} {pct:>6.2f}%   {bar:<24} {feat_name:<24} {desc}")

    print("-" * 88)

    # 7. Nhận xét & Đánh giá định tính
    top_1_idx = sorted_indices[0]
    top_2_idx = sorted_indices[1]
    top_3_idx = sorted_indices[2]

    print("\n💡 PHÂN TÍCH 'NÃO BỘ' AI01:")
    print(f"  1. Yếu tố chi phối lớn nhất: '{features[top_1_idx]}' ({importance_pct[top_1_idx]:.2f}%)")
    print(f"     -> {FEATURE_DESCRIPTIONS.get(features[top_1_idx], '')}")
    print(f"  2. Yếu tố quan trọng thứ 2 : '{features[top_2_idx]}' ({importance_pct[top_2_idx]:.2f}%)")
    print(f"     -> {FEATURE_DESCRIPTIONS.get(features[top_2_idx], '')}")
    print(f"  3. Yếu tố quan trọng thứ 3 : '{features[top_3_idx]}' ({importance_pct[top_3_idx]:.2f}%)")
    print(f"     -> {FEATURE_DESCRIPTIONS.get(features[top_3_idx], '')}")
    
    # Tính tổng % của Top 3
    top3_total = importance_pct[top_1_idx] + importance_pct[top_2_idx] + importance_pct[top_3_idx]
    print(f"  ⭐ Top 3 đặc trưng chiếm tổng cộng {top3_total:.2f}% sức mạnh ra quyết định của AI01.")
    print("=" * 88 + "\n")


if __name__ == "__main__":
    inspect_ai_brain()
