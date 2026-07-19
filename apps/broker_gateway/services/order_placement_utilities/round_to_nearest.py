import math

def round_to_nearest(number, nearest_multiple, nearest_type = "NORMAL"):

    if nearest_type.upper() == "NORMAL":
        return round(number * (1 / nearest_multiple) / (1 / nearest_multiple))

    if nearest_type.upper() == "DOWN":
        return math.floor(number * (1 / nearest_multiple) / (1 / nearest_multiple))

    if nearest_type.upper() == "UP":
        return math.ceil(number * (1 / nearest_multiple) / (1 / nearest_multiple))

    return number
