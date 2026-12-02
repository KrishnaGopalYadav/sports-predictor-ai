import unittest
from app.ml.simulation import player_forecast, champion_challenger_decision, run_simulation


class SimulationTests(unittest.TestCase):
    def test_cricket_player_threshold_probabilities_are_bounded(self):
        result = player_forecast("cricket", "batter", 20, 35, .8)
        self.assertEqual(result["metric"], "runs")
        self.assertTrue(all(0 <= p <= 1 for p in result["threshold_probabilities"].values()))

    def test_unavailable_player_has_zero_probability(self):
        result = player_forecast("football", "forward", 90, .4, 0)
        self.assertTrue(all(p == 0 for p in result["threshold_probabilities"].values()))

    def test_promotion_rejected_for_small_sample(self):
        rows = [{"probabilities":{"home":.6,"away":.4},"actual_result":"home"}]
        result = champion_challenger_decision(rows, rows)
        self.assertEqual(result["decision"], "reject_candidate")
        self.assertIn("minimum sample size of 30 not met", result["reasons"])

    def test_simulation_is_marked_synthetic_and_does_not_promote(self):
        result = run_simulation()
        self.assertTrue(result["simulation"])
        self.assertEqual(result["dataset"], "synthetic_fixture_v1")
        self.assertFalse(result["production_model_changed"])


if __name__ == "__main__":
    unittest.main()
