# Screen Time Setter V2 - Data Handler (with caching)

"""
Google Sheet integration for the new lead source.
Includes caching to reduce API calls.
"""

import gspread
import os
import json
import time
from datetime import datetime

# Config - check local first, then parent
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_CONFIG = os.path.join(BASE_DIR, "config.json")
PARENT_CONFIG = os.path.join(BASE_DIR, "..", "config.json")
CONFIG_FILE = LOCAL_CONFIG if os.path.exists(LOCAL_CONFIG) else PARENT_CONFIG

# Credentials - use setterv2.json for screen time setter (separate quota)
CREDENTIALS_SCREENTIME = os.path.join(BASE_DIR, "..", "setterv2.json")
CREDENTIALS_FALLBACK = os.path.join(BASE_DIR, "..", "credentials.json")
CREDENTIALS_FILE = CREDENTIALS_SCREENTIME if os.path.exists(CREDENTIALS_SCREENTIME) else CREDENTIALS_FALLBACK

# Default Sheet ID
DEFAULT_SHEET_ID = "1pC5JyTIoVK9kjaaPUAVlynlZF0RnupBd4qoNRVLCfu4"

# Column headers
ORIGINAL_HEADERS = ["Submission ID", "Respondent ID", "Submitted at", "Untitled phone number field"]
NEW_HEADERS = ["Country", "Lead Tier", "Owns Business", "Tried Methods", "Name", "Age", "Daily Screen Time", "Stage", "Last Message", "Last Contact", "Status", "Last Message From", "Last Message Time", "Nudge Sent"]

# === CACHING ===
_cache = {
    "leads": [],
    "last_fetch": 0,
    "ttl_seconds": 120  # Cache for 2 minutes to avoid rate limits
}


def get_sheet():
    """Opens the Google Sheet and returns the first worksheet."""
    if not os.path.exists(CREDENTIALS_FILE):
        print("Error: credentials.json not found")
        return None
    
    # Load sheet ID from config
    sheet_id = DEFAULT_SHEET_ID
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r") as f:
                config = json.load(f)
                sheet_id = config.get("screen_time_sheet_id", DEFAULT_SHEET_ID)
        except:
            pass
    
    try:
        gc = gspread.service_account(filename=CREDENTIALS_FILE)
        sh = gc.open_by_key(sheet_id)
        return sh.get_worksheet(0)
    except Exception as e:
        print(f"Sheet Error: {e}")
        return None


def ensure_columns_exist(worksheet):
    """Adds new tracking columns if they don't exist."""
    try:
        headers = worksheet.row_values(1)
        missing = [h for h in NEW_HEADERS if h not in headers]
        
        if missing:
            start_col = len(headers) + 1
            for i, header in enumerate(missing):
                worksheet.update_cell(1, start_col + i, header)
            print(f"Added columns: {missing}")
        
        return True
    except Exception as e:
        print(f"Column setup error: {e}")
        return False


def load_leads(force_refresh=False):
    """
    Loads all leads from the Google Sheet with caching.
    """
    global _cache
    
    now = time.time()
    
    # Return cached data if still valid
    if not force_refresh and _cache["leads"] and (now - _cache["last_fetch"]) < _cache["ttl_seconds"]:
        return _cache["leads"]
    
    worksheet = get_sheet()
    if not worksheet:
        return _cache["leads"]  # Return stale cache if sheet unavailable
    
    # Ensure columns exist (only on first load)
    if not _cache["leads"]:
        ensure_columns_exist(worksheet)
    
    try:
        all_data = worksheet.get_all_records(value_render_option='FORMULA')
        
        leads = []
        for row in all_data:
            if not isinstance(row, dict):
                continue
            phone = row.get("Untitled phone number field", "")
            if not phone:
                continue
            
            phone = str(phone).strip().replace("+", "").replace(" ", "").replace("-", "")
            
            leads.append({
                "row_id": row.get("Submission ID", ""),
                "phone": phone,
                "submitted_at": row.get("Submitted at", ""),
                "country": row.get("Country", ""),
                "lead_tier": row.get("Lead Tier", ""),
                "owns_business": row.get("Owns Business", ""),
                "tried_methods": row.get("Tried Methods", ""),
                "name": row.get("Name", ""),
                "age": row.get("Age", ""),
                "daily_screen_time": row.get("Daily Screen Time", ""),
                "stage": row.get("Stage", ""),
                "last_message": row.get("Last Message", ""),
                "last_contact": row.get("Last Contact", ""),
                "status": row.get("Status", ""),
                "last_message_from": row.get("Last Message From", ""),
                "last_message_time": row.get("Last Message Time", ""),
                "nudge_sent": row.get("Nudge Sent", ""),
            })
        
        # Update cache
        _cache["leads"] = leads
        _cache["last_fetch"] = now
        
        print(f"Loaded {len(leads)} leads from sheet")
        return leads
        
    except Exception as e:
        print(f"Load error: {e}")
        return _cache["leads"]  # Return stale cache on error


def invalidate_cache():
    """Force next load to fetch fresh data."""
    global _cache
    _cache["last_fetch"] = 0


def find_row_by_phone(worksheet, phone: str) -> int:
    """Finds the row number for a phone number."""
    try:
        headers = worksheet.row_values(1)
        phone_col = headers.index("Untitled phone number field") + 1
        all_phones = worksheet.col_values(phone_col)
        
        search_phone = str(phone).strip().replace("+", "").replace(" ", "").replace("-", "")
        
        for idx, cell_phone in enumerate(all_phones):
            if idx == 0:
                continue
            cell_clean = str(cell_phone).strip().replace("+", "").replace(" ", "").replace("-", "")
            if cell_clean == search_phone:
                return idx + 1
        
        return None
    except Exception as e:
        print(f"Find row error: {e}")
        return None


def update_lead(phone: str, **kwargs):
    """Updates lead data in the Google Sheet and invalidates cache."""
    worksheet = get_sheet()
    if not worksheet:
        return False
    
    row_num = find_row_by_phone(worksheet, phone)
    if not row_num:
        print(f"Lead not found: {phone}")
        return False
    
    try:
        headers = worksheet.row_values(1)
        
        field_map = {
            "country": "Country",
            "lead_tier": "Lead Tier",
            "owns_business": "Owns Business",
            "tried_methods": "Tried Methods",
            "name": "Name",
            "age": "Age",
            "daily_screen_time": "Daily Screen Time",
            "stage": "Stage",
            "last_message": "Last Message",
            "last_contact": "Last Contact",
            "status": "Status",
            "last_message_from": "Last Message From",
            "last_message_time": "Last Message Time",
            "nudge_sent": "Nudge Sent",
        }
        
        for field, value in kwargs.items():
            if field in field_map:
                header = field_map[field]
                if header in headers:
                    col_idx = headers.index(header) + 1
                    worksheet.update_cell(row_num, col_idx, str(value))
        
        # Invalidate cache after update
        invalidate_cache()
        
        return True
        
    except Exception as e:
        print(f"Update error: {e}")
        return False


def clear_lead_stage(phone: str):
    """Clears the stage and status for a lead (for testing)."""
    return update_lead(phone, stage="", status="", last_message="", last_contact="")


def get_new_leads():
    """Returns leads that haven't been contacted yet."""
    leads = load_leads()
    return [l for l in leads if not l.get("stage")]


def get_pending_followups(minutes=30):
    """Returns leads that need follow-up."""
    leads = load_leads()
    now = datetime.now()
    pending = []
    
    for lead in leads:
        stage = lead.get("stage", "")
        last_contact = lead.get("last_contact", "")
        
        if stage in ["Opener Sent", "Waiting Reply"]:
            if last_contact:
                try:
                    last_time = datetime.strptime(last_contact, "%Y-%m-%d %H:%M")
                    diff = (now - last_time).total_seconds() / 60
                    if diff >= minutes:
                        pending.append(lead)
                except:
                    pass
    
    return pending


if __name__ == "__main__":
    print("Testing data handler with cache...")
    leads = load_leads()
    print(f"First load: {len(leads)} leads")
    
    # Second load should be cached
    leads2 = load_leads()
    print(f"Cached load: {len(leads2)} leads")
