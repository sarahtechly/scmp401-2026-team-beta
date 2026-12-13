from flask import jsonify
from werkzeug.exceptions import HTTPException


class ApiError(Exception):
    def __init__(self, status, code, message, details=None):
        super().__init__(message)
        self.status, self.code, self.message, self.details = status, code, message, details


# Flask's own errors (unknown URL, wrong method, ...) must also use our JSON format
# and must not be reported as 500 "ERR_INTERNAL".
_HTTP_CODES = {
    400: "ERR_VALIDATION",
    401: "ERR_UNAUTHORIZED",
    403: "ERR_FORBIDDEN",
    404: "ERR_NOT_FOUND",
    429: "ERR_RATE_LIMITED",
}


def register_error_handlers(app):
    @app.errorhandler(ApiError)
    def handle_api_error(e):
        return jsonify(error={"code": e.code, "message": e.message, "details": e.details}), e.status

    @app.errorhandler(HTTPException)
    def handle_http_error(e):
        code = _HTTP_CODES.get(e.code, "ERR_VALIDATION")
        return jsonify(error={"code": code, "message": e.description, "details": None}), e.code

    @app.errorhandler(Exception)
    def handle_other(e):
        app.logger.exception(e)
        return jsonify(error={"code": "ERR_INTERNAL", "message": "Something went wrong. No money was moved."}), 500
