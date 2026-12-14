import time
import logging
from functools import wraps
from typing import Callable, Optional

def retry_on_failure(max_retries: int = 5, delay: int = 5):
    """
    Decorator to retry a function on failure.
    
    Args:
        max_retries: Maximum number of retry attempts
        delay: Delay between retries in seconds
        
    Returns:
        Decorated function that will retry on failure
    """
    def decorator(func: Callable):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if attempt < max_retries - 1:
                        print(f"Attempt {attempt + 1} failed: {e}")
                        print(f"Retrying in {delay} seconds...")
                        time.sleep(delay)
                    else:
                        logging.error(f"Failed after {max_retries} attempts: {e}")
                        return None
        return wrapper
    return decorator

def is_weekend(date_obj) -> bool:
    """Check if a date is a weekend (Saturday or Sunday)"""
    return date_obj.weekday() >= 5  # 5 = Saturday, 6 = Sunday

def get_last_business_day(date_obj) -> Optional:
    """
    Get the last business day before or on the given date.
    Accounts for weekends only.
    """
    from datetime import datetime, timedelta
    
    current = date_obj
    
    # Check if the current day is a business day
    if not is_weekend(current):
        # Current day is a business day - for real-time data, we may not have
        # today's data until market close, so if it's before 3:30PM, use previous day
        current_time = datetime.now().time()
        market_close = datetime.strptime("15:30", "%H:%M").time()
        if current_time < market_close:
            # Before market close, use previous day
            current = current - timedelta(days=1)
        else:
            # After market close, today's data should be available
            return current
    
    # Go back until we find a business day
    while is_weekend(current):
        current = current - timedelta(days=1)
        
    return current
