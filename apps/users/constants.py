ROLE_MASTER = "MASTER"
ROLE_TRADER = "TRADER"
ROLE_CLIENT = "CLIENT"

ROLE_CHOICES = [
    (ROLE_MASTER, "Master"),
    (ROLE_TRADER, "Trader"),
    (ROLE_CLIENT, "Client"),
]

TWO_FACTOR_BASE_URL = "https://2factor.in/API/V1"
TWO_FACTOR_OTP_TEMPLATE_NAME1 = "KNIOTP"

# USERNAME_REGEX = r"^(?![._@])(?!.*[._@]{2})(?!.*@.*@)[a-z0-9._@]{3,30}(?<![._@])$"
USERNAME_REGEX = r"^(?=.{3,30}$)[a-z0-9]+([._@][a-z0-9]+)*$"

RESERVED_USERNAMES = {
    "admin", "root", "support", "help", "api",
    "login", "signup", "logout", "null", "none",
    "system", "staff", "superuser", "username",
    "client", "superadmin"
}

