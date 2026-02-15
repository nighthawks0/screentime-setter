# Clear test stages for screen time leads
# Run this to reset leads for testing

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from screen_time_setter.data_handler_v2 import load_leads, clear_lead_stage

def clear_test_leads():
    """Clears stages for leads that have 'Opener Sent' status."""
    leads = load_leads(force_refresh=True)
    
    cleared = 0
    for lead in leads:
        stage = lead.get("stage", "")
        phone = lead.get("phone", "")
        
        # Only clear leads that were in test
        if stage in ["Opener Sent", "Followup Sent", "Replied", "Active"]:
            print(f"Clearing: {phone} (was: {stage})")
            clear_lead_stage(phone)
            cleared += 1
    
    print(f"\nCleared {cleared} leads. They will appear as 'new' on next run.")

if __name__ == "__main__":
    clear_test_leads()
