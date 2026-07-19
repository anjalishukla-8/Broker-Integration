import re

def check_ip_v4_address(ip_v4_address):

    ip_v4_pattern = r"^(?:(25[0-5]|2[0-4]\d|1\d{2}|[1-9]\d|\d)\.){3}(25[0-5]|2[0-4]\d|1\d{2}|[1-9]\d|\d)$"

    return re.match(ip_v4_pattern, ip_v4_address) is not None
