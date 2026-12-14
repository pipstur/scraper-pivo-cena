from dataclasses import dataclass


@dataclass(slots=True)
class Product:
    slug: str
    name: str
    url: str
    image_url: str | None
    discount: str | None


@dataclass(slots=True)
class Price:
    shop: str
    price: float
    cheapest: bool
    promo: bool
