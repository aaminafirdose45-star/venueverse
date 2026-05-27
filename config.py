# config.py

class Config:
    SECRET_KEY = 'your_secret_password'

    # MySQL Database
    MYSQL_HOST     = 'localhost'
    MYSQL_USER     = 'root'
    MYSQL_PASSWORD = 'your_git_password'   # ← put your password here
    MYSQL_DB       = 'venue_booking'
    MYSQL_CURSORCLASS = 'DictCursor'

    # Twilio WhatsApp
    TWILIO_ACCOUNT_SID = "YOUR_TWILIO_SID"
TWILIO_AUTH_TOKEN = "YOUR_TWILIO_AUTH_TOKEN"
TWILIO_PHONE_NUMBER = "YOUR_TWILIO_NUMBER"