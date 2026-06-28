class AppError(Exception):
    pass

class AuthError(AppError):
    pass

class DuplicateUser(Exception):
    pass