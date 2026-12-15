from src.core.buses import validate_plate

STANDARD_BRANDS = ("Marcopolo", "Irizar", "Comil", "Busscar", "IMCE", "Cepeda")
DOUBLE_DECK_BRANDS = ("Marcopolo", "Busscar", "Comil")


def fleet_brand(company: int, number: int, kind: str) -> str:
    brands = DOUBLE_DECK_BRANDS if kind == "DOBLE_PISO" else STANDARD_BRANDS
    return brands[(company + number) % len(brands)]


def fleet_plate(company: int, number: int) -> str:
    return validate_plate(f"LD{chr(65+company)}-{number:04}")
