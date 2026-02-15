# 📱 ScreenTime Setter

AI-powered appointment setter for coaches using WhatsApp automation.

## Features
- **AI Responder**: Gemini-powered conversation handler
- **WhatsApp Integration**: Green API for messaging
- **Google Calendar**: Automatic scheduling
- **Lead Qualification**: Smart filtering system
- **Data Handler**: SQLite-based lead management

## Tech Stack
- Python 3.x
- Google Gemini API
- Green API (WhatsApp)
- Google Calendar API
- SQLite

## Setup

1. Install dependencies:
```bash
pip install -r requirements.txt
```

2. Configure credentials:
```bash
cp config.example.json config.json
# Edit config.json with your API keys
```

3. Run:
```bash
./start.sh
```

## Configuration
See `config.example.json` for required API keys:
- Gemini API key
- Green API credentials
- Google Calendar ID
- Proxy URL (optional)

## Components
- `screentime_runner.py` - Main orchestrator
- `ai_responder.py` - Gemini conversation handler
- `data_handler_v2.py` - Lead database manager
- `lead_qualifier.py` - Qualification logic

## License
MIT
