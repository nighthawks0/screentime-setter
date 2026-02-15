import sys
import os
import unittest
from unittest.mock import MagicMock, patch

# Add the project root to sys.path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from screen_time_setter.screentime_runner import get_lead_by_phone, run_followup_check

class TestTypeSafety(unittest.TestCase):

    def test_get_lead_by_phone_with_invalid_leads(self):
        """Test that get_lead_by_phone handles strings in the leads list."""
        leads = [
            "invalid_lead_string",
            {"phone": "1234567890", "name": "Test Lead"}
        ]
        # Should not crash and should find the valid lead
        lead = get_lead_by_phone("1234567890", leads)
        self.assertIsNotNone(lead)
        self.assertEqual(lead.get("name"), "Test Lead")

    @patch("screen_time_setter.screentime_runner.ws_bot")
    @patch("screen_time_setter.screentime_runner.get_pending_followups")
    def test_run_followup_check_with_invalid_pending(self, mock_get_pending, mock_ws_bot):
        """Test that run_followup_check handles strings in the pending list."""
        mock_get_pending.return_value = ["not_a_dict", {"phone": "111", "stage": "Opener Sent"}]
        
        # Should not crash
        try:
            run_followup_check()
            print("run_followup_check handled invalid types successfully")
        except Exception as e:
            self.fail(f"run_followup_check crashed with: {e}")

if __name__ == "__main__":
    unittest.main()
