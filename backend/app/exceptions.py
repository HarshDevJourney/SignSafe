"""Domain errors. Services raise these; one handler in main.py maps them to HTTP."""


class AppError(Exception):
    status_code = 400
    code = "bad_request"
    message = "The request could not be processed."

    def __init__(self, message: str | None = None, **extra):
        super().__init__(message or self.message)
        self.message = message or self.message
        self.extra = extra


class LinkInvalidError(AppError):
    status_code, code, message = 404, "link_invalid", "This signing link is not valid."


class LinkExpiredError(AppError):
    status_code, code, message = 410, "link_expired", "This signing link has expired."


class LinkUsedError(AppError):
    status_code, code, message = 409, "link_used", "This document has already been signed."


class OtpExpiredError(AppError):
    status_code, code, message = 400, "otp_expired", "The code has expired. Request a new one."


class OtpInvalidError(AppError):
    status_code, code, message = 400, "otp_invalid", "That code is not correct."


class OtpLockedError(AppError):
    status_code, code, message = 429, "otp_locked", "Too many wrong codes. This request is locked."


class OtpRequiredError(AppError):
    status_code, code, message = 401, "otp_required", "Verify your email code before signing."


class RateLimitError(AppError):
    status_code, code, message = 429, "rate_limited", "Too many requests. Try again later."


class InvalidFileError(AppError):
    status_code, code, message = 400, "invalid_file", "Upload a valid PDF, PNG, JPG or WEBP under the size limit."


class InvalidSignatureError(AppError):
    status_code, code, message = 400, "invalid_signature", "The signature image is not valid."


class EmailDeliveryError(AppError):
    status_code, code, message = 502, "email_failed", "The code could not be sent. Try again."


class SigningFailedError(AppError):
    status_code, code, message = 500, "signing_failed", "Signing failed. Nothing was changed."


class NotFoundError(AppError):
    status_code, code, message = 404, "not_found", "Not found."


class SignedCopyExpiredError(AppError):
    status_code, code = 410, "signed_copy_expired"
    message = "The download copy has expired. The file can still be verified."
