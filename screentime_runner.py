# Screen Time Setter V2 - Main Runner

"""
Main entry point for the Screen Time Autosetter V2.
Handles:
- Outbound openers to new leads
- Incoming message handling
- 30-minute follow-ups
- Qualification extraction
"""

import time
import datetime
import json
import os
import re

# Import shared components
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from auto_setter.green_api_client import GreenAPIClient
from screen_time_setter.data_handler_v2 import (
    load_leads, update_lead, get_new_leads, get_pending_followups
)
from screen_time_setter.lead_qualifier import get_country_tier, calculate_lead_tier, get_lead_routing
from screen_time_setter.ai_responder import generate_reply, extract_qualification_data

# Load Config - check local first, then parent
LOCAL_CONFIG = os.path.join(os.path.dirname(__file__), "config.json")
PARENT_CONFIG = os.path.join(os.path.dirname(__file__), "..", "config.json")
CONFIG_FILE = LOCAL_CONFIG if os.path.exists(LOCAL_CONFIG) else PARENT_CONFIG

try:
    with open(CONFIG_FILE, "r") as f:
        config = json.load(f)
        ID_INSTANCE = config.get("green_api_id", "7103493831")
        API_TOKEN = config.get("green_api_token", "")
except:
    ID_INSTANCE = "7103493831"
    API_TOKEN = ""

# Initialize WhatsApp client
ws_bot = GreenAPIClient(ID_INSTANCE, API_TOKEN)

# --- Message Templates ---
OPENER_MSG_1 = "wsg we're sending this message because you were interested in reducing your screen time"
OPENER_MSG_2 = "what have you tried so far in terms of reducing it?"
FOLLOWUP_MSG = "is everything alright?"
QUALIFICATION_MSG = "nice! quick qs before we set it up: || what's your age and are you an entrepreneur or trying to become one?"


def get_today_str():
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M")


def get_lead_by_phone(phone: str, leads: list) -> dict:
    """Find a lead by phone number."""
    search = str(phone).replace("@c.us", "").replace("+", "").replace(" ", "")[-10:]
    
    for lead in leads:
        if not isinstance(lead, dict):
            continue
        lead_phone = str(lead.get("phone", "")).replace("+", "").replace(" ", "")
        if search in lead_phone:
            return lead
    return None


# Track phones we've already sent to (in-memory protection)
_sent_phones = set()


def verify_lead_stage_from_sheet(phone: str) -> str:
    """
    Directly reads the sheet to get current stage for a phone.
    This bypasses cache to get the true value.
    """
    from screen_time_setter.data_handler_v2 import get_sheet, find_row_by_phone
    
    try:
        worksheet = get_sheet()
        if not worksheet:
            return "UNKNOWN"
        
        row_num = find_row_by_phone(worksheet, phone)
        if not row_num:
            return "NOT_FOUND"
        
        headers = worksheet.row_values(1)
        if "Stage" not in headers:
            return ""
        
        stage_col = headers.index("Stage") + 1
        stage = worksheet.cell(row_num, stage_col).value or ""
        return stage
    except Exception as e:
        print(f"[Verify Error] {e}")
        return "ERROR"


def run_outbound_batch(limit=None):
    """
    Sends opener messages to new leads.
    BULLETPROOF: Verifies each lead's stage directly from sheet before sending.
    
    Args:
        limit: Optional max number of leads to process (for testing)
    """
    global _sent_phones
    
    # Force refresh from sheet to get latest stages
    from screen_time_setter.data_handler_v2 import invalidate_cache
    invalidate_cache()
    
    leads = load_leads(force_refresh=True)
    new_leads = [l for l in leads if isinstance(l, dict) and not l.get("stage")]
    
    # Filter out leads we've already sent to this session
    new_leads = [l for l in new_leads if isinstance(l, dict) and l.get("phone") not in _sent_phones]
    
    # Apply limit if specified
    if limit:
        new_leads = new_leads[:limit]
    
    print(f"[Outbound] Found {len(new_leads)} new leads to process")
    
    actions = 0
    for lead in new_leads:
        phone = lead.get("phone")
        if not phone:
            continue
        
        # === BULLETPROOF CHECK ===
        # Double-check in-memory set
        if phone in _sent_phones:
            print(f" [Skip] Already sent to {phone} this session")
            continue
        
        # CRITICAL: Verify directly from sheet RIGHT NOW
        current_stage = verify_lead_stage_from_sheet(phone)
        if current_stage and current_stage not in ["", "NOT_FOUND"]:
            print(f" [Skip] {phone} already has stage: '{current_stage}'")
            _sent_phones.add(phone)  # Add to prevent future attempts
            continue
        
        if current_stage == "ERROR" or current_stage == "UNKNOWN":
            print(f" [Skip] {phone} - couldn't verify stage, skipping for safety")
            continue
        
        # Mark as sent BEFORE sending (prevents race conditions)
        _sent_phones.add(phone)
        
        # Detect country tier
        country_tier, country_code = get_country_tier(phone)
        
        print(f" -> [Opener] {phone} (Tier {country_tier} - {country_code})")
        
        # Send opener messages
        ws_bot.send_message(phone, OPENER_MSG_1)
        time.sleep(4) # Double Tap Wait
        ws_bot.send_message(phone, OPENER_MSG_2)
        
        # Update lead in sheet IMMEDIATELY
        update_lead(
            phone,
            country=country_code,
            stage="Opener Sent",
            last_message=OPENER_MSG_2[:50],
            last_contact=get_today_str(),
            status="Active",
            last_message_from="bot",
            last_message_time=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
            nudge_sent=""  # Reset nudge on new conversation
        )
        
        actions += 1
        time.sleep(1)
    
    # Invalidate cache after updates
    invalidate_cache()
    
    print(f"[Outbound] Sent {actions} openers")
    return actions


def run_followup_check():
    """
    Checks for leads that need 30-minute follow-up.
    """
    pending = get_pending_followups(minutes=30)
    
    print(f"[Followup] Found {len(pending)} leads needing follow-up")
    
    for lead in pending:
        if not isinstance(lead, dict):
            continue
        phone = lead.get("phone")
        stage = lead.get("stage", "")
        
        # Only follow up on Opener Sent stage
        if stage != "Opener Sent":
            continue
        
        print(f" -> [Followup] {phone}")
        ws_bot.send_message(phone, FOLLOWUP_MSG)
        
        update_lead(
            phone,
            stage="Followup Sent",
            last_message=FOLLOWUP_MSG,
            last_contact=get_today_str(),
            last_message_from="bot",
            last_message_time=datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        )
        
        time.sleep(1)


def run_smart_followup():
    """
    Smart follow-up logic based on who sent the last message and timing.
    
    Rules:
    1. Bot sent last message > 1 day ago → "is everything alright?"
    2. Bot sent last message 30+ min ago AND nudge_sent=False → "is everything alright?" (once)
    3. Lead is booked AND meeting within 30 min → Send reminder
    """
    leads = load_leads()
    now = datetime.datetime.now()
    
    NUDGE_MSG = "is everything alright?"
    REMINDER_MSG = "just reminding, we have a meeting scheduled in 30 min 🔔"
    
    for lead in leads:
        if not isinstance(lead, dict):
            continue
        phone = lead.get("phone")
        stage = lead.get("stage", "")
        last_msg_from = lead.get("last_message_from", "")
        last_msg_time_str = lead.get("last_message_time", "")
        nudge_sent = str(lead.get("nudge_sent", "")).lower() in ["true", "yes", "1"]
        
        # Skip if no phone or already booked/completed/dead
        if not phone or stage in ["Call Booked", "Booked", "Completed", "Dead", "Meeting Done"]:
            continue
        
        # Parse last message time
        try:
            last_msg_time = datetime.datetime.strptime(last_msg_time_str, "%Y-%m-%d %H:%M")
        except:
            continue  # No valid timestamp, skip
        
        time_diff = (now - last_msg_time).total_seconds()
        time_diff_minutes = time_diff / 60
        time_diff_days = time_diff / 86400
        
        # === RULE 1: Bot sent message > 1 day ago ===
        if last_msg_from == "bot" and time_diff_days >= 1:
            print(f" [Smart Followup] 1-day nudge for {phone}")
            ws_bot.send_message(phone, NUDGE_MSG)
            update_lead(
                phone,
                last_message=NUDGE_MSG,
                last_message_from="bot",
                last_message_time=now.strftime("%Y-%m-%d %H:%M"),
                nudge_sent="True"
            )
            time.sleep(1)
            continue
        
        # === RULE 2: Mid-convo 30-min nudge (only once) ===
        if last_msg_from == "bot" and time_diff_minutes >= 30 and not nudge_sent:
            # Only nudge if conversation is ACTIVE (lead has replied, convo ongoing)
            if stage == "Active":
                print(f" [Smart Followup] 30-min nudge for {phone}")
                ws_bot.send_message(phone, NUDGE_MSG)
                update_lead(
                    phone,
                    last_message=NUDGE_MSG,
                    last_message_from="bot",
                    last_message_time=now.strftime("%Y-%m-%d %H:%M"),
                    nudge_sent="True"  # Only send once
                )
                time.sleep(1)
            continue
        
        # === RULE 3: Meeting Reminder (within 30 min) ===
        if stage == "Call Booked":
            try:
                # Check if there's a scheduled meeting within 30 min
                from auto_setter.calendar_integration import get_upcoming_meeting
                meeting_time = get_upcoming_meeting(phone)
                
                if meeting_time:
                    time_to_meeting = (meeting_time - now).total_seconds() / 60
                    
                    if 0 < time_to_meeting <= 30:
                        # Check if reminder already sent
                        last_msg = lead.get("last_message", "")
                        if "reminder" not in last_msg.lower() and "meeting scheduled" not in last_msg.lower():
                            print(f" [Smart Followup] Meeting reminder for {phone}")
                            ws_bot.send_message(phone, REMINDER_MSG)
                            update_lead(
                                phone,
                                last_message=REMINDER_MSG,
                                last_message_from="bot",
                                last_message_time=now.strftime("%Y-%m-%d %H:%M")
                            )
                            time.sleep(1)
            except Exception as e:
                pass  # Calendar check failed, skip silently


def handle_incoming_message(chat_id: str, text: str, leads: list):
    """
    Handles an incoming message from a lead.
    """
    phone = chat_id.replace("@c.us", "")
    lead = get_lead_by_phone(phone, leads)
    
    if not lead:
        print(f" [Skip] Lead not found: {phone}")
        return
    
    stage = lead.get("stage", "")
    lead_phone = lead.get("phone")
    
    # Track that LEAD sent a message (reset nudge flag)
    update_lead(
        lead_phone,
        last_message_from="lead",
        last_message_time=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
        nudge_sent=""  # Reset nudge - lead replied!
    )
    
    print(f" [Incoming] {phone}: {text[:50]}...")
    
    # Get chat history - increased count for better context
    hist_data = ws_bot.get_chat_history(chat_id, count=50)
    formatted_hist = []
    if hist_data:
        # Build full chronological history first
        raw_hist = []
        for m in reversed(hist_data):
            t = ""
            if m.get('textMessage'):
                t = m.get('textMessage')
            elif m.get('textMessageData', {}).get('textMessage'):
                t = m.get('textMessageData', {}).get('textMessage')
            elif m.get('extendedTextMessageData', {}).get('text'):
                t = m.get('extendedTextMessageData', {}).get('text')
            
            role = 'assistant' if m.get('type') == 'outgoing' else 'user'
            if t:
                raw_hist.append({"role": role, "content": t})

        # Smart Filtering: Find the detected start of THIS conversation session
        # Strategy: Look for the last occurrence of OPENER_MSG_1 or OPENER_MSG_2
        start_idx = 0
        opener_1_clean = OPENER_MSG_1.lower().strip()[:20] # partial match safer
        opener_2_clean = OPENER_MSG_2.lower().strip()[:20]

        for i, msg in enumerate(raw_hist):
            content = msg['content'].lower().strip()
            # If we find an opener, this is a potential start point
            if opener_1_clean in content or opener_2_clean in content:
                start_idx = i
        
        # Slice history from the detected start
        formatted_hist = raw_hist[start_idx:]
    
    # Debug: Show last few messages in context
    print(f" [Context] Last 3 msgs: {[m['content'][:40] + '...' for m in formatted_hist[-3:]]}")
    
    # Add current message if not already in history
    if not formatted_hist or formatted_hist[-1]['content'] != text:
        formatted_hist.append({"role": "user", "content": text})
    
    # Get lead tier for reference
    owns_biz_str = str(lead.get("owns_business", "")).lower().strip()
    owns_biz = owns_biz_str in ["yes", "true"]
    try:
        screen_time = float(lead.get("daily_screen_time", 0))
    except:
        screen_time = 0.0
    
    # Check if lead has been DEFINITIVELY qualified
    # Only consider them qualified (eligible for Tier 2) if they explicitly said "no" to entrepreneur
    # OR if they have screen_time data that's below threshold
    # If owns_biz_str is empty or "yes", treat as unqualified (Tier 1 by default)
    owns_biz_answered = owns_biz_str in ["yes", "true", "no", "false"]
    is_qualified = (owns_biz_answered and not owns_biz) or (screen_time > 0 and screen_time <= 4)
    
    # country_tier is used in generate_reply arg
    country_tier, _ = get_country_tier(lead_phone)
    lead_tier = calculate_lead_tier(owns_biz, screen_time, is_qualified)
    
    # Generate AI reply (same as production_runner.py)
    print(f" [AI] Sending {len(formatted_hist)} messages to AI for context...")
    
    # Load separate calendar IDs based on tier
    cal_id_tier1 = config.get("calendar_id_tier1", config.get("calendar_id", "primary"))
    
    # Tier 2 Constraint: No Booking allowed for Tier 2
    target_calendar = cal_id_tier1 if lead_tier == 1 else "NO_BOOKING" 
    
    # DEBUG: Trace tier and calendar
    print(f" [DEBUG] lead_tier={lead_tier}, is_qualified={is_qualified}, target_calendar={target_calendar}")
    
    # Check completeness
    has_name = bool(lead.get("age")) # Row 120 says age, waiting for data_handler update for 'name'
    # Actually data_handler needs update first.
    
    reply, extracted = generate_reply(formatted_hist, lead_name="there", lead_phone=lead_phone, country_tier=country_tier, target_calendar_id=target_calendar)
    
    # Update extracted data if any
    if extracted:
        update_lead(lead_phone, **extracted)
        
        # Recalculate tier if we got new info
        if "owns_business" in extracted or "daily_screen_time" in extracted:
            owns_biz_val = extracted.get("owns_business", lead.get("owns_business", ""))
            owns_biz = str(owns_biz_val).lower() in ["yes", "true"]
            
            screen_time_val = extracted.get("daily_screen_time", lead.get("daily_screen_time", 0))
            try:
                screen_time = float(screen_time_val)
            except:
                screen_time = 0.0
                
            lead_tier = calculate_lead_tier(owns_biz, screen_time)
            update_lead(lead_phone, lead_tier=f"Level {lead_tier}")
    
    if reply:
        print(f" [AI] Generated reply: {reply[:100]}...")
        
        # === BOOKING CHECK (same as production_runner.py) ===
        booking_match = re.search(r"\[BOOK_MEETING: (.*?)\]", reply, re.IGNORECASE)
        if booking_match:
            iso_ts = booking_match.group(1)
            print(f" [Booking] Creating event for {iso_ts}...")
            
            try:
                from auto_setter.calendar_integration import create_calendar_event
                
                # Get lead name from extracted data or lead dict
                booking_name = extracted.get("name", lead.get("name", "Lead"))
                
                # Embed phone in summary so reminder logic can find it
                summ = f"Screen Time Audit - {booking_name} ({lead_phone})"
                link = create_calendar_event(iso_ts, summary=summ)
                
                if link:
                    print(f" [Success] {link}")
                    # Mark as Call Booked
                    update_lead(lead_phone, stage="Call Booked", last_message="[Booking Confirmed]")
            except Exception as e:
                print(f" [Booking Error] {e}")
            
            # Remove the tag from reply
            reply = reply.replace(booking_match.group(0), "").strip()
        
        # Send reply (same as production_runner.py)
        if reply and not reply.startswith("["):
            parts = reply.split("||")
            for p in parts:
                if p.strip():
                    ws_bot.send_message(lead_phone, p.strip())
                    time.sleep(1.5)
            
            # Update stage if not already booked
            if not booking_match:
                update_lead(
                    lead_phone,
                    stage="Active",
                    last_message=reply[:50],
                    last_contact=get_today_str(),
                    last_message_from="bot",
                    last_message_time=datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
                    nudge_sent=""  # Reset nudge on every bot reply
                )
    else:
        print(f" [AI ERROR] No reply generated. Check Gemini API/Proxy.")


def run_listener_loop():
    """
    Main listener loop for incoming messages and follow-ups.
    """
    print("\n=== [Screen Time Setter V2] Starting Listener Loop ===")
    
    buffers = {}  # {chat_id: {'msgs': [], 'last_time': float}}
    _processed_receipts = set()
    _last_reply_time = {}  # {chat_id: timestamp} - Prevents spam
    _processing_chats = set()  # Track which chats are currently being processed
    _processing_lock = threading.Lock()  # Lock for thread-safe access
    _last_content_hash = {}  # {chat_id: (content_hash, timestamp)} - Content deduplication
    DEBOUNCE_SEC = 5.0
    REPLY_COOLDOWN_SEC = 30.0  # Minimum 30 seconds between replies to same chat
    
    last_followup_check = 0
    last_outbound_check = time.time()
    
    while True:
        try:
            current_time = time.time()
            
            # Check for 30-min follow-ups every 5 minutes
            if current_time - last_followup_check > 300:
                last_followup_check = current_time
                threading.Thread(target=run_followup_check, daemon=True).start()
                threading.Thread(target=run_smart_followup, daemon=True).start()  # Smart follow-up
            
            # Check for new leads every hour
            if current_time - last_outbound_check > 3600:
                print("\n[Hourly] Checking for new leads...")
                # Thread the batch so "Double Tap" sleeps don't block listener
                threading.Thread(target=run_outbound_batch, daemon=True).start()
                last_outbound_check = current_time
            
            # Poll for messages
            notification = ws_bot.receive_notification()
            if notification and isinstance(notification, dict):
                receipt_id = notification.get('receiptId')
                body = notification.get('body', {})
                webhook_type = body.get('typeWebhook', '')
            elif notification:
                # Handle unexpected format (like a string error message)
                print(f" [Poll] Unexpected notification format: {type(notification)} - {notification}")
                continue
                
                # ALWAYS delete the notification first to clear queue
                if receipt_id:
                    ws_bot.delete_notification(receipt_id)
                    
                    # Deduplication check
                    if receipt_id in _processed_receipts:
                        continue
                    
                    _processed_receipts.add(receipt_id)
                    # Keep set small
                    if len(_processed_receipts) > 1000:
                        _processed_receipts.pop()

                if webhook_type == 'incomingMessageReceived':
                    sender_data = body.get('senderData', {})
                    chat_id = sender_data.get('chatId')
                    
                    # No timestamp filtering - process all messages like auto_setter
                    
                    msg_data = body.get('messageData', {})
                    type_msg = msg_data.get('typeMessage')
                    
                    text = ""
                    if type_msg in ['textMessage', 'extendedTextMessage']:
                        text = msg_data.get('textMessageData', {}).get('textMessage', '') or \
                               msg_data.get('extendedTextMessageData', {}).get('text', '')
                    elif type_msg == 'imageMessage':
                        text = "[Image]"
                    elif type_msg == 'audioMessage':
                        text = "[Voice]"
                    
                    if text and chat_id:
                        if chat_id not in buffers:
                            buffers[chat_id] = {'msgs': [], 'last_time': 0}
                        
                        buffers[chat_id]['msgs'].append(text)
                        buffers[chat_id]['last_time'] = current_time
                        print(f" [Buffer] {chat_id}: {text[:30]}...")
            
            # Process buffered messages
            if buffers:
                leads = load_leads()
                for chat_id, data in list(buffers.items()):
                    if data['msgs'] and (current_time - data['last_time'] > DEBOUNCE_SEC):
                        # COOLDOWN CHECK - Prevent spam
                        last_reply = _last_reply_time.get(chat_id, 0)
                        if current_time - last_reply < REPLY_COOLDOWN_SEC:
                            # Do NOT delete buffer, just skip processing for now
                            # print(f" [Cooldown] Waiting {chat_id}...")
                            continue
                        
                        # DUPLICATE CHECK - Skip if already processing this chat
                        with _processing_lock:
                            if chat_id in _processing_chats:
                                print(f" [Skip] Already processing {chat_id}")
                                continue
                            _processing_chats.add(chat_id)
                        
                        full_text = " ".join(data['msgs'])
                        
                        # CONTENT DEDUPLICATION - Skip if same content was just processed
                        content_hash = hash(full_text.lower().strip())
                        last_hash_data = _last_content_hash.get(chat_id)
                        if last_hash_data:
                            last_hash, last_hash_time = last_hash_data
                            if content_hash == last_hash and (current_time - last_hash_time) < 60:
                                print(f" [Skip] Duplicate content from {chat_id}")
                                del buffers[chat_id]
                                with _processing_lock:
                                    _processing_chats.discard(chat_id)
                                continue
                        _last_content_hash[chat_id] = (content_hash, current_time)
                        
                        # Define wrapper to remove from processing set when done
                        def process_and_unlock(cid, txt, lds):
                            try:
                                handle_incoming_message(cid, txt, lds)
                            finally:
                                with _processing_lock:
                                    _processing_chats.discard(cid)
                        
                        # Process in background thread to avoid blocking listener
                        threading.Thread(target=process_and_unlock, args=(chat_id, full_text, leads), daemon=True).start()
                        
                        _last_reply_time[chat_id] = current_time  # Mark reply time
                        del buffers[chat_id]
            
            time.sleep(0.1)
            
        except KeyboardInterrupt:
            print("\n[Stopping...]")
            break
        except Exception as e:
            print(f"[Loop Error] {e}")
            time.sleep(1)


if __name__ == "__main__":
    import argparse
    import threading
    
    parser = argparse.ArgumentParser(description="Screen Time Setter V2")
    parser.add_argument("--test", type=int, help="Test mode: only send to first N leads", default=None)
    parser.add_argument("--reset", action="store_true", help="Reset first N leads (use with --test)")
    parser.add_argument("--listen-only", action="store_true", help="Only run listener, no outbound")
    args = parser.parse_args()
    
    print("=== Screen Time Setter V2 ===")
    
    if args.listen_only:
        print("Listen-only mode - no outbound batch")
    elif args.test:
        print(f"Test mode: limiting to first {args.test} lead(s)")
        
        # If --reset flag, clear the first N leads' stages first
        if args.reset:
            print(f"Resetting first {args.test} lead(s) for re-testing...")
            from screen_time_setter.data_handler_v2 import load_leads, clear_lead_stage
            all_leads = load_leads(force_refresh=True)
            for lead in all_leads[:args.test]:
                phone = lead.get("phone")
                if phone:
                    print(f" -> Clearing: {phone}")
                    clear_lead_stage(phone)
            print("Reset complete. Sending openers...")
            time.sleep(1)
        
        run_outbound_batch(limit=args.test)
    else:
        print("Running initial outbound batch...")
        run_outbound_batch()
    
    print("\nStarting listener loop (runs in parallel)...")
    run_listener_loop()

