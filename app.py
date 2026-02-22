import streamlit as st
import pandas as pd
import re
import gspread
import json
import base64
from datetime import datetime
from google.oauth2.service_account import Credentials
import time
import random

# ==========================================
# ⚙️ CONFIGURATION
# ==========================================
GOOGLE_SHEET_ID = "937075273"
SERVICE_ACCOUNT_FILE = "service_account.json"
SCOPES = ["https://www.googleapis.com/auth/spreadsheets"]

# ==========================================
#  GOOGLE SHEETS CONNECTION
# ==========================================
@st.cache_resource
def get_google_sheet():
    try:
        creds = Credentials.from_service_account_file(SERVICE_ACCOUNT_FILE, scopes=SCOPES)
        client = gspread.authorize(creds)
        sheet = client.open_by_key(GOOGLE_SHEET_ID)
        return sheet
    except Exception as e:
        st.error(f"❌ Connection Error: {str(e)}")
        return None

def get_entries_from_sheet():
    sheet = get_google_sheet()
    if sheet:
        try:
            worksheet = sheet.worksheet("entries")
            data = worksheet.get_all_records()
            return pd.DataFrame(data) if data else pd.DataFrame()
        except Exception as e:
            return pd.DataFrame()
    return pd.DataFrame()

def save_entry_to_sheet(data):
    sheet = get_google_sheet()
    if sheet:
        try:
            worksheet = sheet.worksheet("entries")
            existing = worksheet.get_all_records()
            next_id = len(existing) + 1
            row = [
                next_id,
                data['entry_type'],
                data['client_name'],
                data['contact_number'],
                data['email'],
                data['city'],
                data['property_type'],
                data['budget_min'],
                data['budget_max'],
                data['price'],
                data['bedrooms'],
                data['bathrooms'],
                data['special_requirements'],
                datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            ]
            worksheet.append_row(row)
            return next_id
        except Exception as e:
            return None
    return None

def save_communication_log(data):
    """Save communication log to Google Sheet"""
    sheet = get_google_sheet()
    if sheet:
        try:
            # Create log worksheet if not exists
            try:
                log_sheet = sheet.worksheet("communication_log")
            except:
                log_sheet = sheet.add_worksheet("communication_log", rows=1000, cols=10)
                log_sheet.append_row(['timestamp', 'session_id', 'mode', 'user_input', 'system_response', 'phone', 'match_found', 'match_count'])
            
            log_sheet.append_row([
                datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                data.get('session_id', 'unknown'),
                data.get('mode', 'text'),
                data.get('user_input', '')[:500],
                data.get('system_response', '')[:500],
                data.get('phone', ''),
                data.get('match_found', False),
                data.get('match_count', 0)
            ])
        except Exception as e:
            st.error(f"Log error: {str(e)}")

# ==========================================
# 🧠 SMART TEXT PARSER
# ==========================================
def parse_property_description(text):
    data = {
        'entry_type': 'SELLER',
        'client_name': '',
        'contact_number': '',
        'email': '',
        'city': '',
        'property_type': 'HOUSE',
        'budget_min': 0.0,
        'budget_max': 0.0,
        'price': 0.0,
        'bedrooms': 0,
        'bathrooms': 0,
        'special_requirements': ''
    }
    
    if not text or len(text) < 10:
        return data
    
    text_upper = text.upper()
    
    if any(w in text_upper for w in ['WANT TO BUY', 'LOOKING FOR', 'REQUIRED', 'NEED', 'WANTED']):
        data['entry_type'] = 'BUYER'
    elif any(w in text_upper for w in ['SELL', 'FOR SALE', 'SELLING', 'HAVE']):
        data['entry_type'] = 'SELLER'
    
    if 'APARTMENT' in text_upper or 'FLAT' in text_upper:
        data['property_type'] = 'APARTMENT'
    elif 'LAND' in text_upper or 'PLOT' in text_upper:
        data['property_type'] = 'LAND'
    elif 'COMMERCIAL' in text_upper or 'SHOP' in text_upper:
        data['property_type'] = 'COMMERCIAL'
    elif 'HOUSE' in text_upper or 'HOME' in text_upper:
        data['property_type'] = 'HOUSE'
    
    bed_match = re.search(r'(\d+)\s*(?:bedroom|bed|br|bhk)', text_upper)
    if bed_match:
        data['bedrooms'] = int(bed_match.group(1))
    
    bath_match = re.search(r'(\d+)\s*(?:bathroom|bath|toilet)', text_upper)
    if bath_match:
        data['bathrooms'] = int(bath_match.group(1))
    
    million_match = re.search(r'(?:rs\.?\s*)?(\d+(?:\.\d+)?)\s*(?:million|mn|m)', text_upper)
    if million_match:
        data['price'] = float(million_match.group(1)) * 1000000
    
    if data['price'] == 0:
        rs_match = re.search(r'(?:rs\.?\s*)(\d+(?:,\d+)*)', text_upper)
        if rs_match:
            try:
                data['price'] = float(rs_match.group(1).replace(',', ''))
            except:
                pass
    
    perch_match = re.search(r'(\d+(?:\.\d+)?)\s*perch(?:es)?', text_upper)
    if perch_match:
        data['special_requirements'] = f"Size: {perch_match.group(1)} perches"
    
    cities = ['COLOMBO', 'GALLE', 'KANDY', 'NEGOMBO', 'KURUNEGALA', 'JAFFNA', 'MATARA', 'KALUTARA', 'GAMPAHA']
    for city in cities:
        if city in text_upper:
            area_match = re.search(rf'{city}\s*(\d+)?', text_upper)
            if area_match and area_match.group(1):
                data['city'] = f"{city.title()} {area_match.group(1)}"
            else:
                data['city'] = city.title()
            break
    
    phone_match = re.search(r'(07[01245678]\d{7}|011\d{7})', text)
    if phone_match:
        data['contact_number'] = phone_match.group(1)
    
    email_match = re.findall(r'[\w\.-]+@[\w\.-]+\.\w+', text)
    if email_match:
        data['email'] = email_match[0]
    
    features = []
    if 'GARAGE' in text_upper or 'PARKING' in text_upper:
        features.append('Parking')
    if 'NEW' in text_upper:
        features.append('Newly Built')
    if 'SCHOOL' in text_upper:
        features.append('Near Schools')
    if 'HOSPITAL' in text_upper:
        features.append('Near Hospitals')
    if 'MARKET' in text_upper:
        features.append('Near Market')
    
    if features:
        if data['special_requirements']:
            data['special_requirements'] += " | " + ", ".join(features)
        else:
            data['special_requirements'] = ", ".join(features)
    
    return data

# ==========================================
# 🧮 MATCHING ENGINE
# ==========================================
def find_matches_for_new_entry(new_entry, all_entries):
    matches = []
    
    if new_entry['entry_type'] == 'SELLER':
        candidates = all_entries[all_entries['entry_type'] == 'BUYER']
    else:
        candidates = all_entries[all_entries['entry_type'] == 'SELLER']
    
    for _, candidate in candidates.iterrows():
        score = calculate_match_score(new_entry, candidate)
        if score >= 60:
            match_type = 'Exact' if score >= 90 else 'Similar'
            matches.append({
                'score': score,
                'match_type': match_type,
                'other_party': candidate.get('client_name', 'Unknown'),
                'contact': candidate.get('contact_number', 'N/A'),
                'city': candidate.get('city', ''),
                'price': candidate.get('price', candidate.get('budget_max', 0)),
                'bedrooms': candidate.get('bedrooms', 0)
            })
    
    return sorted(matches, key=lambda x: x['score'], reverse=True)

def calculate_match_score(entry1, entry2):
    score = 0
    
    if entry1.get('city') and entry2.get('city'):
        if entry1['city'].upper() == entry2['city'].upper():
            score += 30
        elif entry1['city'].upper() in entry2['city'].upper():
            score += 15
    
    price1 = entry1.get('price', 0) or entry1.get('budget_max', 0)
    price2 = entry2.get('price', 0) or entry2.get('budget_max', 0)
    
    if price1 > 0 and price2 > 0:
        if price1 == price2:
            score += 30
        elif abs(price1 - price2) / max(price1, price2) <= 0.1:
            score += 20
        elif abs(price1 - price2) / max(price1, price2) <= 0.2:
            score += 10
    
    beds1 = entry1.get('bedrooms', 0)
    beds2 = entry2.get('bedrooms', 0)
    
    if beds1 > 0 and beds2 > 0:
        if beds1 == beds2:
            score += 20
        elif abs(beds1 - beds2) <= 1:
            score += 10
    
    if entry1.get('property_type') and entry2.get('property_type'):
        if entry1['property_type'].upper() == entry2['property_type'].upper():
            score += 20
    
    return min(score, 100)

# ==========================================
# 🎤 VOICE ASSISTANT FUNCTIONS
# ==========================================
def get_avatar():
    """Randomly select avatar (boy or girl)"""
    avatars = [
        {
            'name': 'Sara',
            'gender': 'female',
            'image': '👧',
            'greeting': 'Hello! I\'m Sara, your property matchmaker assistant!',
            'voice_pitch': '1.1'
        },
        {
            'name': 'Kavin',
            'gender': 'male',
            'image': '👦',
            'greeting': 'Hi there! I\'m Kavin, here to help you find your perfect property!',
            'voice_pitch': '0.9'
        }
    ]
    return random.choice(avatars)

def generate_voice_html(text, pitch='1.0'):
    """Generate HTML5 speech synthesis"""
    return f"""
    <script>
    function speak() {{
        if ('speechSynthesis' in window) {{
            var msg = new SpeechSynthesisUtterance();
            msg.text = "{text}";
            msg.rate = 0.9;
            msg.pitch = {pitch};
            msg.volume = 1;
            window.speechSynthesis.speak(msg);
        }}
    }}
    speak();
    </script>
    """

def get_system_messages():
    """Return system messages for different stages"""
    return {
        'greeting': [
            "Welcome to Sri Lanka's Smart Property Matchmaking System!",
            "I'm here to help you find your perfect property match in seconds!",
            "Let me assist you in finding the best property opportunities!"
        ],
        'processing': [
            "Our AI is analyzing your requirements against 1000+ properties in our database...",
            "We're matching your needs with verified buyers and sellers across Sri Lanka...",
            "Our smart algorithm is finding the best matches for you right now...",
            "This system saves you hours of property searching - let me find your match!"
        ],
        'match_found': "Great news! I found matching properties for you!",
        'no_match': "Thank you for your patience. Let me check the availability...",
        'request_phone': "To connect you with matches, may I have your phone number please?",
        'goodbye': [
            "Thank you for using our service! Have a wonderful day!",
            "We'll contact you soon with updates. Take care!",
            "Your property journey starts here. We're here to help!"
        ]
    }

# ==========================================
# 🎨 MAIN APPLICATION
# ==========================================
def main():
    st.set_page_config(page_title="🏠 Property Matchmaker", layout="centered", page_icon="🏠")
    
    # Initialize session state
    if 'session_id' not in st.session_state:
        st.session_state.session_id = f"session_{datetime.now().strftime('%Y%m%d%H%M%S')}_{random.randint(1000,9999)}"
    if 'mode_selected' not in st.session_state:
        st.session_state.mode_selected = False
    if 'avatar' not in st.session_state:
        st.session_state.avatar = None
    if 'phone_collected' not in st.session_state:
        st.session_state.phone_collected = False
    if 'process_complete' not in st.session_state:
        st.session_state.process_complete = False
    
    # Custom CSS
    st.markdown("""
    <style>
    .avatar-box {
        text-align: center;
        padding: 20px;
        background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
        border-radius: 15px;
        color: white;
        margin: 20px 0;
    }
    .avatar-image {
        font-size: 80px;
        margin: 10px 0;
    }
    .chat-bubble {
        background: #f0f0f0;
        padding: 15px;
        border-radius: 15px;
        margin: 10px 0;
        border-left: 4px solid #667eea;
    }
    .match-success {
        background: linear-gradient(135deg, #11998e 0%, #38ef7d 100%);
        padding: 20px;
        border-radius: 15px;
        color: white;
        text-align: center;
    }
    .match-pending {
        background: linear-gradient(135deg, #f093fb 0%, #f5576c 100%);
        padding: 20px;
        border-radius: 15px;
        color: white;
        text-align: center;
    }
    </style>
    """, unsafe_allow_html=True)
    
    # ==========================================
    # MODE SELECTION SCREEN
    # ==========================================
    if not st.session_state.mode_selected:
        st.title("🏠 Property Matchmaker")
        st.markdown("### 👋 Welcome! How would you like to communicate?")
        
        col1, col2 = st.columns(2)
        
        with col1:
            if st.button("💬 Text Mode", type="primary", use_container_width=True, key="text_btn"):
                st.session_state.mode_selected = True
                st.session_state.mode = 'text'
                st.rerun()
        
        with col2:
            if st.button("🎤 Voice Mode", type="primary", use_container_width=True, key="voice_btn"):
                st.session_state.mode_selected = True
                st.session_state.mode = 'voice'
                st.session_state.avatar = get_avatar()
                st.rerun()
        
        st.markdown("---")
        st.info("🔒 Your information is private and secure. We only show availability, not property details.")
    
    # ==========================================
    # VOICE MODE
    # ==========================================
    elif st.session_state.mode == 'voice':
        avatar = st.session_state.avatar
        
        # Avatar Display
        st.markdown(f"""
        <div class="avatar-box">
            <div class="avatar-image">{avatar['image']}</div>
            <h3>{avatar['name']} - Your Property Assistant</h3>
        </div>
        """, unsafe_allow_html=True)
        
        # Greeting (First Time)
        if not st.session_state.get('greeted', False):
            greeting_msg = random.choice(get_system_messages()['greeting'])
            st.markdown(f'<div class="chat-bubble">🎤 {greeting_msg}</div>', unsafe_allow_html=True)
            st.components.v1.html(generate_voice_html(greeting_msg, avatar['voice_pitch']), height=0)
            st.session_state.greeted = True
            
            # Log greeting
            save_communication_log({
                'session_id': st.session_state.session_id,
                'mode': 'voice',
                'user_input': 'Session started',
                'system_response': greeting_msg
            })
        
        st.divider()
        
        # Property Input
        st.markdown("### 📝 Tell Me About Your Property")
        description = st.text_area(
            "Speak or type your property details:",
            placeholder="I have a house to sell in Colombo 3. 4 bedrooms, 3 bathrooms...",
            height=150,
            key="voice_description"
        )
        
        # Phone Collection
        if not st.session_state.phone_collected:
            phone = st.text_input("📞 Your Phone Number (Required for matching)", 
                                  placeholder="07XXXXXXXX",
                                  key="voice_phone")
            
            if phone and len(phone) >= 10:
                st.session_state.phone_collected = True
                st.session_state.user_phone = phone
                st.success("✅ Phone number saved!")
        
        # Submit
        if st.button("🔍 Find Matches", type="primary", use_container_width=True, key="voice_submit"):
            if description and st.session_state.phone_collected:
                with st.spinner(""):
                    # Show processing messages with voice
                    processing_msgs = get_system_messages()['processing']
                    for i, msg in enumerate(processing_msgs[:2]):
                        st.markdown(f'<div class="chat-bubble">💬 {msg}</div>', unsafe_allow_html=True)
                        if i == 0:
                            st.components.v1.html(generate_voice_html(msg, avatar['voice_pitch']), height=0)
                        time.sleep(1.5)
                    
                    # Process
                    data = parse_property_description(description)
                    data['contact_number'] = st.session_state.user_phone
                    data['client_name'] = 'Voice User'
                    
                    if data['entry_type'] == 'BUYER':
                        data['budget_max'] = data['price']
                        data['budget_min'] = data['price'] * 0.8
                        data['price'] = 0
                    
                    all_entries = get_entries_from_sheet()
                    matches = find_matches_for_new_entry(data, all_entries)
                    entry_id = save_entry_to_sheet(data)
                    
                    # Show Results
                    st.divider()
                    
                    if matches:
                        st.markdown(f"""
                        <div class="match-success">
                            <h2>🎉 YES! MATCHES AVAILABLE!</h2>
                            <p>We found <strong>{len(matches)}</strong> potential matches for you!</p>
                        </div>
                        """, unsafe_allow_html=True)
                        
                        success_msg = get_system_messages()['match_found']
                        st.components.v1.html(generate_voice_html(success_msg, avatar['voice_pitch']), height=0)
                        
                        # Show masked contact
                        if matches[0]['contact'] and len(matches[0]['contact']) >= 10:
                            masked = matches[0]['contact'][:4] + " XXX XXXX"
                        else:
                            masked = "07XX XXX XXXX"
                        
                        st.markdown(f"""
                        <div style="text-align: center; padding: 20px; background: #e8f5e9; border-radius: 10px; margin: 20px 0;">
                            <h3>📞 Call This Number:</h3>
                            <h1 style="color: #2e7d32; font-size: 32px;">{masked}</h1>
                            <p>Reference ID: <strong>{entry_id}</strong></p>
                        </div>
                        """, unsafe_allow_html=True)
                        
                        # Log match
                        save_communication_log({
                            'session_id': st.session_state.session_id,
                            'mode': 'voice',
                            'user_input': description[:200],
                            'system_response': f'Match found: {len(matches)} matches',
                            'phone': st.session_state.user_phone,
                            'match_found': True,
                            'match_count': len(matches)
                        })
                        
                    else:
                        st.markdown(f"""
                        <div class="match-pending">
                            <h2>📋 Availability Checked</h2>
                            <p>Your details have been registered in our database.</p>
                            <p>We'll contact you when matches become available!</p>
                        </div>
                        """, unsafe_allow_html=True)
                        
                        no_match_msg = get_system_messages()['no_match']
                        st.components.v1.html(generate_voice_html(no_match_msg, avatar['voice_pitch']), height=0)
                        
                        st.success(f"✅ Registered! Reference ID: {entry_id}")
                        
                        # Log no match
                        save_communication_log({
                            'session_id': st.session_state.session_id,
                            'mode': 'voice',
                            'user_input': description[:200],
                            'system_response': 'No matches available',
                            'phone': st.session_state.user_phone,
                            'match_found': False,
                            'match_count': 0
                        })
                    
                    # Goodbye
                    st.divider()
                    goodbye_msg = random.choice(get_system_messages()['goodbye'])
                    st.markdown(f'<div class="chat-bubble">👋 {goodbye_msg}</div>', unsafe_allow_html=True)
                    st.components.v1.html(generate_voice_html(goodbye_msg, avatar['voice_pitch']), height=0)
                    
                    st.session_state.process_complete = True
            
            else:
                st.error("⚠️ Please provide property details and phone number")
        
        # Back button
        if st.button("🔄 Start Over"):
            for key in list(st.session_state.keys()):
                st.session_state[key] = False
            st.rerun()
    
    # ==========================================
    # TEXT MODE
    # ==========================================
    else:
        st.title("🏠 Property Matchmaker")
        st.markdown("### 📝 Tell Us About Your Property")
        st.info("🔒 Your information is private. We only show availability, not property details.")
        
        description = st.text_area(
            "Describe Your Property",
            placeholder="I have a house to sell in Colombo 3. 4 bedrooms, 3 bathrooms...",
            height=150,
            key="text_description"
        )
        
        col1, col2 = st.columns(2)
        with col1:
            contact_name = st.text_input("Your Name", key="text_name")
            contact_phone = st.text_input("Phone Number *", placeholder="07XXXXXXXX", key="text_phone")
        with col2:
            contact_email = st.text_input("Email", placeholder="your@email.com", key="text_email")
        
        if st.button("🔍 Find Matches", type="primary", use_container_width=True, key="text_submit"):
            if description and len(description) >= 20:
                if not contact_phone and not contact_email:
                    st.error("⚠️ Please provide phone or email")
                else:
                    with st.spinner("🔍 Analyzing and searching for matches..."):
                        # Simulate processing time
                        progress = st.progress(0)
                        for i in range(100):
                            time.sleep(0.02)
                            progress.progress(i + 1)
                        
                        data = parse_property_description(description)
                        data['client_name'] = contact_name
                        data['contact_number'] = contact_phone or data['contact_number']
                        data['email'] = contact_email or data['email']
                        
                        if data['entry_type'] == 'BUYER':
                            data['budget_max'] = data['price']
                            data['budget_min'] = data['price'] * 0.8
                            data['price'] = 0
                        
                        all_entries = get_entries_from_sheet()
                        matches = find_matches_for_new_entry(data, all_entries)
                        entry_id = save_entry_to_sheet(data)
                        
                        st.divider()
                        
                        if matches:
                            st.success("🎉 **YES! MATCHES AVAILABLE!**")
                            st.write(f"We found **{len(matches)}** potential matches for you!")
                            
                            # Show masked contact
                            if matches[0]['contact'] and len(matches[0]['contact']) >= 10:
                                masked = matches[0]['contact'][:4] + " XXX XXXX"
                            else:
                                masked = "07XX XXX XXXX"
                            
                            st.markdown(f"""
                            <div style="text-align: center; padding: 20px; background: #e8f5e9; border-radius: 10px; margin: 20px 0;">
                                <h3>📞 Call This Number:</h3>
                                <h1 style="color: #2e7d32; font-size: 32px;">{masked}</h1>
                                <p>Reference ID: <strong>{entry_id}</strong></p>
                            </div>
                            """, unsafe_allow_html=True)
                            
                            st.info("📞 Call the number above to discuss further!")
                            
                            # Log
                            save_communication_log({
                                'session_id': st.session_state.session_id,
                                'mode': 'text',
                                'user_input': description[:200],
                                'system_response': f'Match found: {len(matches)}',
                                'phone': contact_phone,
                                'match_found': True,
                                'match_count': len(matches)
                            })
                            
                        else:
                            st.warning("😔 **Sorry, No Matches Available at the Moment**")
                            st.write("""
                            ✅ **What happens next:**
                            - We've saved your details in our database
                            - We'll notify you when matches become available
                            - You'll receive an SMS/Email with match details
                            """)
                            st.success(f"✅ Registered! Reference ID: {entry_id}")
                            
                            # Log
                            save_communication_log({
                                'session_id': st.session_state.session_id,
                                'mode': 'text',
                                'user_input': description[:200],
                                'system_response': 'No matches available',
                                'phone': contact_phone,
                                'match_found': False,
                                'match_count': 0
                            })
        
        if st.button("🔄 Start Over", key="text_reset"):
            for key in list(st.session_state.keys()):
                st.session_state[key] = False
            st.rerun()
    
    # Footer
    st.divider()
    st.markdown("""
    <div style='text-align: center; color: gray; font-size: 12px;'>
        <p>🏠 Real Estate Matchmaker | Quick • Free • Private</p>
        <p>🔒 Your data is secure. We only show availability, not property details.</p>
    </div>
    """, unsafe_allow_html=True)

if __name__ == "__main__":
    main()