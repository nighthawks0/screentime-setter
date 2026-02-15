# Screen Time Setter V2 - AI Responder
# Simplified to match auto_setter/ai_setter.py proven pattern

"""
Gemini-powered AI for handling conversations.
Uses the same setup as the main ai_setter.py
"""

import os
import re
import json
import datetime
import time
from google import genai
from google.genai import types

# Config - check local first, then parent
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOCAL_CONFIG = os.path.join(BASE_DIR, "config.json")
PARENT_CONFIG = os.path.join(BASE_DIR, "..", "config.json")
CONFIG_FILE = LOCAL_CONFIG if os.path.exists(LOCAL_CONFIG) else PARENT_CONFIG
KB_FILE = os.path.join(BASE_DIR, "knowledge_base_v2.txt")

# Load API Key
GEMINI_API_KEY = None
if os.path.exists(CONFIG_FILE):
    try:
        with open(CONFIG_FILE, "r") as f:
            config = json.load(f)
            GEMINI_API_KEY = config.get("gemini_api_key")
    except:
        pass

if not GEMINI_API_KEY:
    print("Warning: GEMINI_API_KEY not found in config.json")


def load_knowledge_base():
    """Load the knowledge base prompt."""
    try:
        if os.path.exists(KB_FILE):
            with open(KB_FILE, "r", encoding="utf-8") as f:
                return f.read()
    except:
        pass
    return "You are a helpful assistant for screen time reduction."


def extract_qualification_data(text: str) -> dict:
    """
    Extracts qualification data from AI response or user message.
    Returns dict with extracted fields.
    """
    data = {}
    
    # Find [EXTRACT: field=value] patterns in AI response
    extracts = re.findall(r"\[EXTRACT:\s*(\w+)=([^\]]+)\]", text, re.IGNORECASE)
    
    for field, value in extracts:
        field = field.lower().strip()
        value = value.strip()
        
        if field == "age":
            age_match = re.search(r"(\d+)", value)
            if age_match:
                data["age"] = int(age_match.group(1))
        elif field == "entrepreneur":
            value_lower = value.lower()
            if "yes" in value_lower or "true" in value_lower:
                data["owns_business"] = "Yes"
            elif "aspiring" in value_lower or "trying" in value_lower:
                data["owns_business"] = "Aspiring"
            else:
                data["owns_business"] = "No"
        elif field == "tried_methods":
            data["tried_methods"] = value
        elif field == "name":
            data["name"] = value
        elif field == "screen_time":
            # Extract hours (e.g., "5 hours", "5", "5h")
            hours_match = re.search(r"(\d+(\.\d+)?)", value)
            if hours_match:
                data["daily_screen_time"] = float(hours_match.group(1))
    
    return data


def generate_reply(conversation_history: list, lead_name: str = "there", lead_phone: str = None, country_tier: int = 1, target_calendar_id: str = "primary") -> tuple:
    """
    Generates a reply using Gemini 2.0 Flash (same setup as ai_setter.py).
    
    Returns: (reply_text, extracted_data)
    """
    if not GEMINI_API_KEY:
        return "[AI Error: No API Key]", {}
    
    # Load knowledge base
    base_prompt = load_knowledge_base()
    
    # Format conversation for Gemini (same as ai_setter.py)
    formatted_contents = []
    for msg in conversation_history:
        if not isinstance(msg, dict):
            continue
        role = "user" if msg.get("role") == "user" else "model"
        
        parts = []
        content_text = msg.get("content", "")
        if content_text:
            parts.append(types.Part.from_text(text=content_text))
        
        # Handle media if present
        media = msg.get("media")
        if media:
            try:
                parts.append(types.Part.from_bytes(data=media["data"], mime_type=media["mime_type"]))
            except Exception as e:
                print(f"[AI] Error attaching media: {e}")
        
        if parts:
            formatted_contents.append(types.Content(role=role, parts=parts))
    
    if not formatted_contents:
        return "...", {}
    
    # === CALENDAR INTEGRATION ===
    # Only fetch slots if valid calendar ID provided
    slots_str = "NO SLOTS AVAILABLE"
    
    if target_calendar_id and target_calendar_id != "NO_BOOKING":
        print(f"[Calendar DEBUG] Entering slot fetch. calendar_id={target_calendar_id}")
        try:
            import sys
            sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            from auto_setter.calendar_integration import get_next_available_slots
            
            # Clean proxy env for calendar
            if 'HTTPS_PROXY' in os.environ: del os.environ['HTTPS_PROXY']
            if 'HTTP_PROXY' in os.environ: del os.environ['HTTP_PROXY']
            
            slots = get_next_available_slots(days_ahead=3, lead_phone=lead_phone, calendar_id=target_calendar_id)
            print(f"[Calendar DEBUG] Fetched slots for {lead_phone}: {slots}")
            slots_str = ", ".join(slots)
        except Exception as e:
            print(f"[Calendar] Slots fetch error: {e}")
            slots_str = ""

        # Ensure slots_str is never empty for Tier 1
        if not slots_str:
            slots_str = "No specific slots found. ASK: 'what time works best for you?'"
    else:
        # Tier 2 Lead: No Booking
        slots_str = "DO NOT OFFER CALL. Tier 2 Lead (No Booking)."
    
    # Build context (same pattern as ai_setter.py)
    today_str = datetime.datetime.now().strftime("%Y-%m-%d %A")
    
    booking_instruction = ""
    if target_calendar_id != "NO_BOOKING":
        booking_instruction = (
            f"TODAY IS: {today_str}\n"
            "BOOKING LOGIC:\n"
            "1. CHECK 'AVAILABLE SLOTS' ABOVE: It contains ALL valid times for the next 5 days.\n"
            "2. IF USER PROPOSES A TIME ('can we do wednesday 5pm?'): Check if it exists in the list. If yes, say YES ('ok that works') and book it.\n"
            "3. IF OFFERING TIMES: Only suggest the 2-3 earliest slots (don't list all 20).\n"
            "4. PRIORITIZE: Booking ASAP (Today/Tomorrow).\n"
            "5. FINAL STEP: Output '[BOOK_MEETING: YYYY-MM-DDTHH:MM:SS] confirmed message...'"
        )
    else:
        booking_instruction = (
            "IMPORTANT: THIS IS A TIER 2 LEAD. DO NOT SCHEDULE A CALL.\n"
            "Your goal is to provide value, give tips, and check in on them.\n"
            "If they ask for a call, politely decline by saying you are fully booked but happy to help here."
        )
    
    # Detect if ongoing conversation (same as ai_setter.py)
    history_count = len(conversation_history)
    if history_count > 1:
        last_user_msg = ""
        for msg in reversed(conversation_history):
            if msg.get("role") == "user":
                last_user_msg = msg.get("content", "")[:100]
                break
        context_hint = (
            f"\n\n=== CONTEXT: ONGOING CONVERSATION ({history_count} messages) ===\n"
            f"This is NOT a cold lead. You've already been chatting.\n"
            f"LAST USER MESSAGE: \"{last_user_msg}\"\n"
            f"RESPOND DIRECTLY to what they just said. Do NOT re-introduce yourself.\n"
        )
    else:
        context_hint = "\n\n=== CONTEXT: NEW LEAD (first contact) ===\nUse the opener strategy.\n"
    
    system_prompt = (
        f"{base_prompt}\n\n"
        f"AVAILABLE SLOTS: {slots_str}\n"
        f"{booking_instruction}\n"
        f"{context_hint}"
        "=== ABSOLUTE RULES ===\n"
        "1. NEVER give tips, advice, or suggestions about screen time reduction.\n"
        "2. NEVER ask 'what have you tried?' or probe their struggles further.\n"
        "3. ALWAYS pivot to booking a call. Your ONLY goal is: 'do u have time for a quick call today or tomorrow?'\n"
        "4. MAX 20 WORDS PER MESSAGE. MAX 3 MESSAGES (SEPARATED BY '||'). LOWERCASE ONLY.\n"
        "5. PHASE 1 OUTPUT FORMAT (MANDATORY): [empathy] || do u have time for a quick call today or tomorrow?\n"
        "   YOU MUST ALWAYS INCLUDE THE CALL REQUEST AFTER THE ||. NO EXCEPTIONS.\n"
        "6. PHASE DETECTION: Check your previous messages! If you ALREADY asked 'do u have time for a call', you are in Phase 2+.\n"
        "   - If user says 'no', 'I can't', 'busy' → Go to Phase 2 (risk-free offer)\n"
        "   - DO NOT repeat Phase 1 empathy. Move forward in the script.\n"
        "=== EXAMPLES (FOLLOW THESE STRICTLY) ===\n"
        "User: I've tried app blockers but they don't work.\n"
        "Bad AI: yeah that sucks. have you tried grayscale mode?\n"
        "Good AI: yeah blockers never really work long term || do u have time for a quick call today or tomorrow?\n\n"
        "User: Nothing works for me.\n"
        "Bad AI: maybe try leaving your phone in another room.\n"
        "Good AI: totally get that, it's frustrating when nothing sticks || do u have time for a quick call today or tomorrow?\n\n"
        "User: I have zero willpower lol.\n"
        "Bad AI: you just need to build better habits.\n"
        "Good AI: yeah willpower alone never sticks || do u have time for a quick call today or tomorrow?\n\n"
        "--- PHASE 2 TRANSITION EXAMPLE ---\n"
        "Context: AI already asked 'do u have time for a quick call today or tomorrow?'\n"
        "User: I can't / No / I'm busy\n"
        "Bad AI: totally get that it's frustrating || do u have time for a quick call today or tomorrow? (WRONG - REPEATING PHASE 1)\n"
        "Good AI: totally get that. look, if you hop on this call, we'll see if you're a fit for the 1-on-1 help. || if you aren't, we'll just give you access to the free community. || so no matter what, you gain something. do you have time today or tomorrow?\n"
        "=== END EXAMPLES ===\n"
        "If you detect age/entrepreneur/name/screen_time info, include [EXTRACT: field=value] tags.\n"
        "DO NOT say you are sending a link. Just confirm the time. Example: 'bet. cya at 5pm'."
    )
    
    config = types.GenerateContentConfig(
        system_instruction=system_prompt,
        temperature=0.1,
        response_modalities=["TEXT"]
    )
    
    # Load proxy from config (same as ai_setter.py)
    proxy_url = None
    try:
        with open(CONFIG_FILE, "r") as f:
            creds = json.load(f)
            proxy_url = creds.get("proxy_url")
    except:
        pass
    
    try:
        # Enable proxy for Gemini (JIT pattern from ai_setter.py)
        if proxy_url:
            os.environ['HTTPS_PROXY'] = proxy_url
            os.environ['HTTP_PROXY'] = proxy_url
        
        # Create client and call
        client = genai.Client(api_key=GEMINI_API_KEY, http_options={"api_version": "v1alpha"})
        
        response = client.models.generate_content(
            model="gemini-2.5-flash",
            contents=formatted_contents,
            config=config
        )
        
        if response.text:
            reply = response.text.lower()
            
            # Extract qualification data
            extracted = extract_qualification_data(reply)
            
            # Remove extraction tags from reply
            clean_reply = re.sub(r"\[extract:[^\]]+\]", "", reply, flags=re.IGNORECASE).strip()
            
            return clean_reply, extracted
        
        return "...", {}
        
    except Exception as e:
        error_str = str(e)
        if "403" in error_str or "400" in error_str:
            print(f"[AI CRITICAL] Geo/Proxy Error: {e}")
            return None, {}
        elif "429" in error_str:
            print(f"[AI CRITICAL] Rate Limit: {e}")
            return None, {}
        else:
            print(f"[AI Error] {e}")
            return None, {}
    
    finally:
        # Cleanup proxy (same as ai_setter.py)
        if 'HTTPS_PROXY' in os.environ:
            del os.environ['HTTPS_PROXY']
        if 'HTTP_PROXY' in os.environ:
            del os.environ['HTTP_PROXY']


if __name__ == "__main__":
    # Test
    test_history = [
        {"role": "assistant", "content": "wsg this message was sent to you because you were interested in reducing your screen time"},
        {"role": "assistant", "content": "what have you tried so far with reducing your screen time?"},
        {"role": "user", "content": "ive tried app blockers and grayscale but nothing really works"}
    ]
    
    reply, data = generate_reply(test_history, "Test User")
    print(f"Reply: {reply}")
    print(f"Extracted: {data}")
