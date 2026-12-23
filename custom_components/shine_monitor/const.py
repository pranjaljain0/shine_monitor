"""Constants for the Shine Monitor integration."""

DOMAIN = "shine_monitor"

API_BASE_URL = "http://api.shinemonitor.com/public/"
UPDATE_INTERVAL_MINUTES = 5
REAUTH_INTERVAL_HOURS = 24
DEVICE_REFRESH_INTERVAL_HOURS = 1
REQUEST_TIMEOUT_SECONDS = 30
MAX_DEVICES_TO_POLL = 10
MAX_REAUTH_RETRIES = 1

DEFAULT_CURRENCY = "₹"

CONF_COMPANY_KEY = "company_key"
CONF_PLANT_ID = "plant_id"
CONF_PLANT_NAME = "plant_name"
CONF_TOKEN = "token"
CONF_SECRET = "secret"
