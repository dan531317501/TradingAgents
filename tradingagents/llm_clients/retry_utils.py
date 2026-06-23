"""Retry utilities for transient network errors during LLM API calls."""

import logging

logger = logging.getLogger(__name__)

# Number of retry attempts (total attempts = max_attempts, i.e. 1 initial + max_attempts-1 retries)
_MAX_ATTEMPTS = 3

# Base delay in seconds for exponential backoff: delay = base_delay * 2^(attempt-1) + jitter
_BASE_DELAY = 1.0


def _is_transient_network_error(exception: BaseException) -> bool:
    """Return True if the exception is a transient network error worth retrying."""
    # Use duck-typing to avoid importing optional packages
    exc_type = type(exception).__name__
    exc_module = type(exception).__module__ or ""

    # httpx: ReadTimeout, ConnectTimeout, RemoteProtocolError, etc.
    if exc_module.startswith("httpx") and "HTTPError" in exc_type:
        return True
    if exc_module.startswith("httpx") and "Timeout" in exc_type:
        return True
    if exc_module.startswith("httpx") and "ConnectError" in exc_type:
        return True
    if exc_module.startswith("httpx") and "RemoteProtocolError" in exc_type:
        return True
    if exc_module.startswith("httpx") and "NetworkError" in exc_type:
        return True

    # requests: Timeout, ConnectionError, etc.
    if exc_module.startswith("requests") and exc_type in (
        "Timeout", "ConnectionError", "ConnectTimeout", "ReadTimeout",
    ):
        return True
    if isinstance(exception, ConnectionError):
        return True
    if isinstance(exception, TimeoutError):
        return True

    # Also catch ConnectionError and TimeoutError from builtins
    if exc_type in ("ConnectionError", "TimeoutError") and not exc_module:
        return True

    # socket-level errors
    if exc_module == "builtins" and "gaierror" in exc_type.lower():
        return True
    try:
        import socket
        if isinstance(exception, socket.gaierror):
            return True
        if isinstance(exception, socket.timeout):
            return True
    except ImportError:
        pass

    return False


def retry_on_network_error(func):
    """Decorator that retries on transient network errors with exponential backoff.

    Retries up to 3 total attempts with base 1.0s delay and jitter.
    Only catches transient network errors (timeouts, connection resets, DNS failures).
    Non-network errors are re-raised immediately.
    """
    import time
    import random
    from functools import wraps

    @wraps(func)
    def wrapper(*args, **kwargs):
        last_exception = None
        for attempt in range(1, _MAX_ATTEMPTS + 1):
            try:
                return func(*args, **kwargs)
            except Exception as e:
                last_exception = e
                if not _is_transient_network_error(e):
                    raise
                if attempt < _MAX_ATTEMPTS:
                    delay = _BASE_DELAY * (2 ** (attempt - 1)) + random.uniform(0, 1)
                    logger.warning(
                        "LLM call failed with transient network error "
                        "[%s: %s], retrying in %.1fs (attempt %d/%d)",
                        type(e).__name__, e, delay, attempt, _MAX_ATTEMPTS,
                    )
                    time.sleep(delay)
                else:
                    logger.error(
                        "LLM call failed after %d attempts: %s: %s",
                        _MAX_ATTEMPTS, type(e).__name__, e,
                    )
        raise last_exception  # type: ignore[misc]
    return wrapper
