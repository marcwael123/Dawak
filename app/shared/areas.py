"""Canonical names for the known legacy pharmacy areas."""

_CANONICAL = {
    "dokki": "Dokki, Giza",
    "maadi": "Maadi, Cairo",
    "nasr city": "Nasr City, Cairo",
}


def normalize_area(area):
    """Resolve known aliases and preserve unfamiliar place names."""
    area = area.strip()
    locality, separator, city = area.partition(",")
    canonical = _CANONICAL.get(locality.strip().lower())
    if canonical and (not separator or city.strip().lower() == canonical.split(", ")[1].lower()):
        return canonical
    return area
