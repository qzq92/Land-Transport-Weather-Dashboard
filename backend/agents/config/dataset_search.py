"""Resource limits and terminal messages for assisted dataset search."""

MAX_QUERY_LENGTH = 200
MAX_DECISION_RESPONSE_BYTES = 16_384
MODEL_TIMEOUT_SECONDS = 8.0
RATE_WINDOW_SECONDS = 60.0
OPENAI_DECISIONS_URL = "https://api.openai.com/v1/decisions"

OUT_OF_SCOPE_MESSAGE = "I am unable to proceed with your request"
UNSUPPORTED_SOURCE_MESSAGE = "This version only searches Data.gov.sg."
UNAVAILABLE_MESSAGE = "The dataset assistant is unavailable. Try keyword search."
