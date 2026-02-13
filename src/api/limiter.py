from slowapi import Limiter
from slowapi.util import get_remote_address

# Initialize the rate limiter
# key_func=get_remote_address uses the client's IP address to track limits
limiter = Limiter(key_func=get_remote_address)
