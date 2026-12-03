"""Regression checks for invalid training inputs and honest serving behavior."""
import csv
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from neko_ai.runtime import clean_history, forecast_series, load_bundle, score_tuition
from neko_ai.train import TUITION_FEATURES, train_series, train_tuition

AI_ROOT = Path(__file__).resolve().parents[1]


class TrainingGuards(unittest.TestCase):
    def write_csv(self, path, rows):
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    def test_absent_feature_cannot_be_silently_zero_filled(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tuition.csv"
            self.write_csv(path, [{"student_id": "case-1", "is_overdue_t9": "1"}])
            with self.assertRaisesRegex(ValueError, "missing columns"):
                train_tuition(path)

    def test_duplicate_students_cannot_cross_splits(self):
        row = {feature: "0" for feature in TUITION_FEATURES}
        row.update(student_id="same-student", is_overdue_t9="1")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tuition.csv"
            self.write_csv(path, [row, row])
            with self.assertRaisesRegex(ValueError, "unique student IDs"):
                train_tuition(path)

    def test_target_conflict_is_rejected(self):
        row = {feature: "0" for feature in TUITION_FEATURES}
        row.update(student_id="case-1", is_overdue_t9="1", t9_status_norm="PAID")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "tuition.csv"
            self.write_csv(path, [row])
            with self.assertRaisesRegex(ValueError, "labels disagree"):
                train_tuition(path)

    def test_sparse_sql_history_does_not_create_a_trained_model(self):
        history = [{"month": f"2026-{month:02}", "value": month} for month in range(6, 10)]
        with self.assertRaisesRegex(ValueError, "at least 12"):
            train_series(history, "enrollment", {}, "operational_sql")

    def test_missing_month_is_not_fabricated_as_zero(self):
        with self.assertRaisesRegex(ValueError, "gap"):
            clean_history([{"month": "2026-07", "value": 10}, {"month": "2026-09", "value": 20}])

    def test_future_probabilities_are_not_exposed_without_sql_mapping(self):
        bundle = load_bundle(AI_ROOT / "models")
        result = score_tuition(bundle, {"outstanding": 1000000, "overdue_days": 31})
        self.assertEqual(result["action_risk"], "HIGH")
        self.assertIsNone(result["probability"])
        self.assertFalse(result["validated"])

    def test_unmatched_live_history_has_no_archive_fallback(self):
        bundle = load_bundle(AI_ROOT / "models")
        result = forecast_series(bundle, "revenue", [
            {"month": "2026-07", "value": 100}, {"month": "2026-08", "value": 200},
            {"month": "2026-09", "value": 300}], horizon=3)
        self.assertEqual(result["validated_horizons"], [])
        self.assertTrue(result["is_scenario"])
        self.assertEqual(result["points"], [])
        self.assertEqual(result["method"], "unavailable")


if __name__ == "__main__":
    unittest.main()
