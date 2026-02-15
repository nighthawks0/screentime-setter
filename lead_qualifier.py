# Screen Time Setter V2 - Lead Qualifier
# Updated with 2026 country tiers

"""
Lead tier calculation based on:
- Country tier (from phone prefix) - 2026 data
- Entrepreneur status
- Has tried screen time reduction methods
"""

# === TIER DEFINITIONS (MATCHING V1) ===

# Tier 1: Highest purchasing power, advanced economies
TIER_1_COUNTRIES = {
    "US", "GB", "CA", "AU", "NZ", "IE", "DE", "FR", "NL", "SE", "NO", "DK", 
    "CH", "SG", "AE", "AT", "BE", "FI", "IT", "LU", "ES"
}

# Tier 2: Emerging economies, good purchasing power, growing tech
TIER_2_COUNTRIES = {
    "AR", "BR", "CN", "CZ", "CY", "EE", "GR", "HK", "HU", "IL", "IS", "JP", 
    "KR", "KW", "LT", "LV", "MT", "MY", "PL", "PT", "QA", "RO", "RU", "SA", 
    "SI", "SK", "TW", "TR", "UY", "VN", "ZA", "MX"
}

# Mapping of phone prefixes to country codes (for direct lookup)
PREFIX_MAP = {
    '1': 'US', '44': 'GB', '61': 'AU', '45': 'DK', '46': 'SE', '47': 'NO', 
    '49': 'DE', '33': 'FR', '31': 'NL', '353': 'IE', '64': 'NZ', '41': 'CH', 
    '65': 'SG', '971': 'AE', '43': 'AT', '32': 'BE', '358': 'FI', '39': 'IT', 
    '352': 'LU', '34': 'ES',
    # Tier 2 Prefixes (Common ones)
    '974': 'QA', '965': 'KW', '966': 'SA', '82': 'KR', '81': 'JP', 
    '852': 'HK', '886': 'TW', '972': 'IL', '48': 'PL', '351': 'PT', 
    '30': 'GR', '55': 'BR', '27': 'ZA', '52': 'MX', '90': 'TR'
}

# Tier 3: Lower purchasing power (not listed - default)
# Includes: India (91), Indonesia (62), Nigeria (234), 
# Bangladesh (880), Pakistan (92), most of Africa/Asia

def get_country_tier(phone_number: str) -> tuple:
    """
    Returns (tier, country_code) from phone number.
    Phone format: "4542408325" (country code + number, no +)
    """
    phone = str(phone_number).strip()
    clean_phone = "".join(filter(str.isdigit, phone))
    
    # Try longest prefix match first (3 digits down to 1)
    country_code = "Unknown"
    
    # Check 3-digit prefixes
    if len(clean_phone) >= 3 and clean_phone[:3] in PREFIX_MAP:
        country_code = PREFIX_MAP[clean_phone[:3]]
    # Check 2-digit prefixes
    elif len(clean_phone) >= 2 and clean_phone[:2] in PREFIX_MAP:
        country_code = PREFIX_MAP[clean_phone[:2]]
    # Check 1-digit prefixes
    elif len(clean_phone) >= 1 and clean_phone[:1] in PREFIX_MAP:
        country_code = PREFIX_MAP[clean_phone[:1]]
        
    # Determine Tier based on Code
    if country_code in TIER_1_COUNTRIES:
        return (1, country_code)
    elif country_code in TIER_2_COUNTRIES:
        return (2, country_code)
    
    # Default to Tier 3
    return (3, country_code)


def calculate_lead_tier(is_entrepreneur: bool, daily_screen_time_hours: float, is_qualified: bool = False) -> int:
    """
    Calculate lead tier based on User's Logic:
    IF Is_Entrepreneur = True AND Daily_Screen_Time > 4 hours: Mark as Tier 1 Lead.
    ELSE: Mark as Tier 2 Lead.
    
    IMPORTANT: If the lead is NOT yet qualified (no answers to qualification Qs),
    we DEFAULT TO TIER 1 (allow booking) until proven otherwise.
    
    Returns: 1 (Tier 1 - High Value) or 2 (Tier 2 - Low Value)
    """
    # If not qualified yet, assume Tier 1 to allow booking while we gather info
    if not is_qualified:
        return 1
    
    # Only after qualification do we apply the real logic
    if is_entrepreneur and daily_screen_time_hours > 4:
        return 1 # Tier 1 (Human)
    return 2 # Tier 2 (AI)


def get_lead_routing(lead_tier: int) -> str:
    """
    Determines who handles the lead based on tier.
    Tier 1 -> Human closer
    Tier 2 -> No Booking (Chat only)
    """
    if lead_tier == 1:
        return "Human"
    return "NO_BOOKING"


if __name__ == "__main__":
    # Test cases
    test_phones = [
        "4542408325",   # 45 = Denmark (Tier 1)
        "918979878702", # 91 = India (Tier 3)
        "18152234934",  # 1 = US (Tier 1)
        "447553004416", # 44 = UK (Tier 1)
        "33612345678",  # 33 = France (Tier 1 in 2026)
        "5511999999999", # 55 = Brazil (Tier 2)
        "6281234567890", # 62 = Indonesia (Tier 3)
    ]
    
    for phone in test_phones:
        tier, country = get_country_tier(phone)
        print(f"{phone} -> Tier {tier} ({country})")
    
    print("\n--- Lead Tier Tests ---")
    print(f"Tier 1 + Entrepreneur: Level {calculate_lead_tier(1, True, False)}")  # 3
    print(f"Tier 1 + No Entrepreneur: Level {calculate_lead_tier(1, False, False)}")  # 2
    print(f"Tier 2 + Entrepreneur + Tried: Level {calculate_lead_tier(2, True, True)}")  # 2
    print(f"Tier 2 + No Entrepreneur: Level {calculate_lead_tier(2, False, False)}")  # 1
    print(f"Tier 3: Level {calculate_lead_tier(3, True, True)}")  # 1
