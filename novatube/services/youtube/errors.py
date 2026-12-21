"""Error types for YouTube integration, with user-facing messages."""
from __future__ import annotations

from novatube.services.http import NetworkError


class YouTubeError(Exception):
    user_message = "Something went wrong while talking to YouTube."

    def __init__(self, message: str = "", reason: str = "", status: int = 0):
        super().__init__(message or self.user_message)
        self.reason = reason
        self.status = status


class NotConfiguredError(YouTubeError):
    user_message = "Add a YouTube Data API key in Settings → Account to load YouTube content."


class InvalidKeyError(YouTubeError):
    user_message = "The YouTube Data API key was rejected. Check it in Settings → Account."


class ApiDisabledError(YouTubeError):
    user_message = "YouTube Data API v3 isn't enabled for this Google Cloud project yet."


class QuotaExceededError(YouTubeError):
    user_message = "Today's YouTube API quota is used up. Cached content stays available; quota resets at midnight Pacific Time."


class AuthRequiredError(YouTubeError):
    user_message = "Sign in with your Google account to do this."


class AuthExpiredError(YouTubeError):
    user_message = "Your Google sign-in expired. Please sign in again."


class ForbiddenError(YouTubeError):
    user_message = "YouTube refused this request."


class NotFoundError(YouTubeError):
    user_message = "This item is unavailable — it may be private or removed."


class ApiError(YouTubeError):
    pass


def friendly_message(exc: BaseException) -> str:
    if isinstance(exc, NetworkError):
        return "Can't reach YouTube. Check your internet connection."
    if isinstance(exc, YouTubeError):
        if type(exc) in (ApiError, ForbiddenError) and str(exc) and str(exc) != exc.user_message:
            return f"{exc.user_message} ({exc})"
        return exc.user_message
    return f"Unexpected error: {exc}"


__all__ = [
    "ApiDisabledError", "ApiError", "AuthExpiredError", "AuthRequiredError", "ForbiddenError",
    "InvalidKeyError", "NetworkError", "NotConfiguredError", "NotFoundError", "QuotaExceededError",
    "YouTubeError", "friendly_message",
]
