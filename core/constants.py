"""
Constants shared by the plugin.
"""

# LINE Messaging API base URLs (the general API and the content download API are on different hosts)
LINE_API = "https://api.line.me/v2"
LINE_DATA_API = "https://api-data.line.me/v2"

# LINE hard limits: at most 5000 characters per text message, at most 5 messages per reply/push
LINE_MAX_TEXT = 5000
LINE_MAX_MESSAGES = 5

# Loading animation lasts at most 60 seconds (LINE requires a multiple of 5, 5-60)
LOADING_SECONDS_TEXT = 20
LOADING_SECONDS_IMAGE = 60

# Upper limit for waiting on Dify; must be below the plugin daemon's request limit for the endpoint (default 120 seconds),
# so a timeout becomes a handleable exception in our code instead of being cut off silently from outside
DIFY_TIMEOUT_SECONDS = 110

# HTTP timeout for LINE API calls (seconds)
LINE_HTTP_TIMEOUT = 10
LINE_DOWNLOAD_TIMEOUT = 30

# Maximum number of event IDs kept in the de-duplication list
DEDUP_MAX_ITEMS = 200

# Command that clears the conversation history
CLEAR_COMMAND = "/clearconversationhistory"

# How long a cached image stays valid (seconds): Dify usually fetches it within seconds; 10 minutes is enough and limits storage use
IMAGE_CACHE_TTL_SECONDS = 600
# Endpoint path where the plugin serves images (must match endpoints/linebot_image.yaml)
IMAGE_SERVE_PATH = "/img"
# Endpoint path for the one-click webhook setup (must match endpoints/setup*.yaml)
SETUP_PATH = "/setup"
