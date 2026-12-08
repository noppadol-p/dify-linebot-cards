"""
core package: the service layer of the Line Bot plugin.

- constants     constants (LINE API URLs, message limits, timeouts)
- line_client   LINE Messaging API wrapper (signature check, reply/push, loading animation, quota)
- formatting    Dify answer -> LINE message list (text splitting, images, FlexMessage)
- storage       conversation ID storage and webhook event de-duplication
- dify_service  calls the Dify Chatflow and uploads files through the SDK

endpoints/linebot.py only receives the webhook and orchestrates the flow (controller);
the actual logic lives here so it can be tested on its own.
"""
