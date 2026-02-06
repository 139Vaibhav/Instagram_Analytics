import time
import json
from collections import deque
from google.genai.errors import ClientError
from .gemini_client import client

# Gemini rate limiting: Reduced to 15 requests per 60 seconds to be safer with free tier
MAX_REQUESTS_PER_WINDOW = 15
WINDOW_SECONDS = 60
MAX_RETRIES = 3
_gemini_request_times = deque()

def _parse_retry_delay(error: ClientError) -> float:
    """
    Extract retry delay from Gemini API 429 error response.
    Returns delay in seconds, or 60 seconds as default.
    """
    import re
    try:
        # First, try to parse from error message string (most reliable)
        error_str = str(error)
        if 'Please retry in' in error_str:
            # Extract number from "Please retry in X.XXs"
            match = re.search(r'retry in ([\d.]+)s', error_str)
            if match:
                delay = float(match.group(1))
                return delay + 1.0  # Add 1 second buffer
        
        # Try response_json
        error_dict = getattr(error, 'response_json', {})
        if error_dict:
            # Check details array for RetryInfo
            details = error_dict.get('error', {}).get('details', [])
            for detail in details:
                if detail.get('@type') == 'type.googleapis.com/google.rpc.RetryInfo':
                    retry_delay_seconds = detail.get('retryDelay', '0s')
                    # Parse "39s" format
                    if isinstance(retry_delay_seconds, str) and retry_delay_seconds.endswith('s'):
                        return float(retry_delay_seconds[:-1]) + 1.0
                    elif isinstance(retry_delay_seconds, (int, float)):
                        return float(retry_delay_seconds) + 1.0
    except Exception:
        pass
    
    # Default: wait 60 seconds if we can't parse
    return 60.0

def _rate_limited_generate_content(prompt: str, retry_count: int = 0):
    """
    Ensure we do at most MAX_REQUESTS_PER_WINDOW Gemini calls per WINDOW_SECONDS.
    Also handles 429 errors with proper backoff.
    """
    now = time.time()

    # Drop timestamps older than the window
    while _gemini_request_times and now - _gemini_request_times[0] > WINDOW_SECONDS:
        _gemini_request_times.popleft()

    # If we're already at the limit, wait until the oldest call falls out of the window
    if len(_gemini_request_times) >= MAX_REQUESTS_PER_WINDOW:
        wait_for = WINDOW_SECONDS - (now - _gemini_request_times[0]) + 0.01
        if wait_for > 0:
            print(f"Rate limit: waiting {wait_for:.2f} seconds...")
            time.sleep(wait_for)
        
        now = time.time()
        while _gemini_request_times and now - _gemini_request_times[0] > WINDOW_SECONDS:
            _gemini_request_times.popleft()

    _gemini_request_times.append(time.time())

    try:
        return client.models.generate_content(
            model="gemini-2.0-flash-lite",
            contents=prompt.strip(),
        )
    except ClientError as e:
        # Check if it's a 429 error by looking at response_json or error code
        error_code = None
        is_429 = False
        try:
            # Try to get status code from args (first argument passed to ClientError)
            if e.args and len(e.args) > 0:
                error_code = e.args[0]
                if error_code == 429:
                    is_429 = True
            # Also check response_json
            response_json = getattr(e, 'response_json', {})
            if response_json:
                error_code = response_json.get('error', {}).get('code')
                if error_code == 429:
                    is_429 = True
            # Fallback: check error message string
            if not is_429 and '429' in str(e):
                is_429 = True
        except Exception:
            pass
        
        # Handle 429 (quota exceeded) errors
        if is_429:
            if retry_count >= MAX_RETRIES:
                raise Exception(
                    f"Max retries ({MAX_RETRIES}) exceeded for 429 error. "
                    "You may have hit your daily quota limit. Please try again tomorrow or check your API quota."
                ) from e
            
            retry_delay = _parse_retry_delay(e)
            print(f"429 error (quota exceeded). Waiting {retry_delay:.2f} seconds before retry {retry_count + 1}/{MAX_RETRIES}...")
            time.sleep(retry_delay)
            
            # Remove the failed request from our tracking
            if _gemini_request_times:
                _gemini_request_times.pop()
            
            # Retry with exponential backoff
            return _rate_limited_generate_content(prompt, retry_count=retry_count + 1)
        else:
            # Re-raise other errors
            raise
    