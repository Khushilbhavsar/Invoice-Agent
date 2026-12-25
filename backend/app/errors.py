"""Problems that are shown to the person using the app, in plain words."""


class AppError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "This invoice was not found.")


def out_of_date() -> AppError:
    return AppError(409, "VERSION_CONFLICT", "This invoice was updated. Please refresh.")
