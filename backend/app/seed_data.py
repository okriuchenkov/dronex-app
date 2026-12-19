"""Demo content from M1 (docs/handover/m1.md). Coordinates are (lng, lat) inside the service area."""
import re
from decimal import ROUND_HALF_UP, Decimal
from itertools import product as combos

ADDRESS = ("New York, 34, Worth St.", -74.0066, 40.7178)

# name -> (category, address, lng, lat)
SHOPS = {
    "American Eagle": ("clothes", "Broadway & Liberty St", -74.0094, 40.7095),
    "DXL": ("clothes", "Greenwich St & Rector St", -74.0139, 40.7079),
    "Colson Patisserie": ("food", "Hudson St & Chambers St", -74.0095, 40.7157),
    "Pet Supplies Plus": ("animals", "Canal St & Lafayette St", -73.9995, 40.7197),
    "Meds Pharmacy": ("medicine", "Water St & Fulton St", -74.0045, 40.7075),
    "Tribeca Care Pharmacy": ("medicine", "Duane St & Hudson St", -74.0086, 40.7171),
    "Seaport Drugstore": ("medicine", "South St & Peck Slip", -74.0011, 40.7076),
    "Samsung Service Center": ("electronics", "Church St & Warren St", -74.0087, 40.7148),
}

# (shop, title, percent, logo)
PROMOS = [
    ("DXL", "-5% on delivery", 5, "/promos/dxl.svg"),
    ("Samsung Service Center", "-20% on delivery", 20, "/promos/samsung.svg"),
    ("American Eagle", "-20% on delivery", 20, "/promos/american-eagle.svg"),
]

CARDS = [("visa", "0055", "09/28", True), ("visa", "8668", "03/29", False)]

# (tracking number, shop, amount, taxes) in M1 order; the first awaits payment, two fly, the rest are delivered.
ORDERS = [
    ("FD554385773PW", "American Eagle", 22, 2.84),
    ("FG345633445PN", "DXL", 35, 3.1),
    ("GF838777484HH", "Colson Patisserie", 18, 1.6),
    ("PS774512093US", "Pet Supplies Plus", 27, 2.4),
    ("YY5433748333RF", "Meds Pharmacy", 12, 1.07),
    ("RE6377436673PP", "Samsung Service Center", 49, 4.36),
]

# older history: shop cycle for 18 delivered orders spread over the last ~3 months
PAST_SHOPS = ["American Eagle", "Colson Patisserie", "Meds Pharmacy", "DXL", "Pet Supplies Plus",
              "Samsung Service Center", "Colson Patisserie"]



# --- M6b catalog (docs/spec/2026-12-19-m6b-catalog-cart-design.md, appendix). Names are generic, texts are ours.
# Pharmacies sell one shared list; the price factor is against Meds Pharmacy.
PHARMACIES = {"Meds Pharmacy": Decimal("1"), "Tribeca Care Pharmacy": Decimal("1.08"), "Seaport Drugstore": Decimal("0.93")}
BASE_QUANTITY = {"medicine": 30}  # a shelf row's quantity per category; others 20
DEFAULT_QUANTITY = 20
# (shop, product, variant label) -> quantity: the showcase, so that "4 left", "2 left" and "Out of stock" are always there
SHOWCASE = {
    ("Meds Pharmacy", "Paracetamol 500 mg", "10 tablets"): 12, ("Tribeca Care Pharmacy", "Paracetamol 500 mg", "10 tablets"): 4,
    ("Seaport Drugstore", "Paracetamol 500 mg", "10 tablets"): 25, ("Seaport Drugstore", "Paracetamol 500 mg", "20 tablets"): 2,
    ("Meds Pharmacy", "Ibuprofen 200 mg", "20 tablets"): 0,
}
SIZES, COLORS = ["S", "M", "L", "XL"], ["White", "Black", "Navy"]
# (name, category, description, {option: [values]}, price, or one price per value of the first option)
PHARMACY_PRODUCTS = [
    ("Paracetamol 500 mg", "medicine", "Pain and fever relief tablets.", {"Pack": ["10 tablets", "20 tablets"]}, [3.2, 5.4]),
    ("Ibuprofen 200 mg", "medicine", "Anti-inflammatory tablets for pain and fever.", {"Pack": ["10 tablets", "20 tablets"]}, [3.9, 6.5]),
    ("Aspirin 325 mg", "medicine", "Pain relief tablets.", {"Pack": ["20 tablets"]}, 4.1),
    ("Cetirizine 10 mg", "medicine", "Allergy relief tablets.", {"Pack": ["10 tablets"]}, 5.6),
    ("Vitamin C 500 mg", "medicine", "Daily vitamin C tablets.", {"Pack": ["30 tablets"]}, 6.9),
    ("Vitamin D3 1000 IU", "medicine", "Vitamin D3 softgels.", {"Pack": ["60 softgels"]}, 8.5),
    ("Throat lozenges", "medicine", "Soothing lozenges for a sore throat.", {"Flavour": ["Honey-lemon", "Mint"]}, 3.8),
    ("Saline nasal spray", "medicine", "Saline nasal spray, 30 ml.", {}, 4.9),
    ("Cough syrup", "medicine", "Cough syrup, 120 ml.", {}, 7.2),
    ("Antacid chewables", "medicine", "Chewable antacid tablets, 24 tablets.", {}, 4.6),
    ("Oral rehydration salts", "medicine", "Oral rehydration salts, 10 sachets.", {}, 5.9),
    ("Adhesive bandages", "medicine", "Adhesive bandage strips.", {"Pack": ["20 strips", "40 strips"]}, [2.9, 4.8]),
    ("Antiseptic spray", "medicine", "Antiseptic spray for small cuts, 50 ml.", {}, 5.3),
    ("Digital thermometer", "medicine", "Digital thermometer with a clear display.", {}, 9.9),
    ("Hand sanitizer gel", "medicine", "Hand sanitizer gel, 100 ml.", {}, 2.5),
]
SHOP_PRODUCTS = {
    "American Eagle": [
        ("Classic crew T-shirt", "clothes", "Soft cotton crew neck T-shirt.", {"Size": SIZES, "Color": COLORS}, 19),
        ("Slim fit jeans", "clothes", "Slim fit stretch denim.", {"Size": ["30", "32", "34"], "Color": ["Indigo", "Black"]}, 49),
        ("Hoodie", "clothes", "Warm fleece hoodie.", {"Size": ["S", "M", "L"], "Color": ["Grey", "Olive"]}, 45),
        ("Baseball cap", "clothes", "Cotton baseball cap with an adjustable strap.", {"Color": ["Black", "Beige"]}, 18),
        ("Crew socks", "clothes", "Cotton crew socks, 3 pairs.", {"Size": ["M", "L"]}, 12),
    ],
    "DXL": [
        ("Oxford shirt", "clothes", "Button-down Oxford shirt.", {"Size": ["XL", "2XL", "3XL"], "Color": ["White", "Light blue"]}, 55),
        ("Knit sweater", "clothes", "Soft knit sweater.", {"Size": ["XL", "2XL", "3XL"], "Color": ["Cream", "Grey"]}, 49),
        ("Chino pants", "clothes", "Straight chino pants.", {"Size": ["40", "42", "44"], "Color": ["Khaki", "Navy"]}, 59),
        ("Leather belt", "clothes", "Leather belt with a metal buckle.", {"Size": ["44", "48"], "Color": ["Brown", "Black"]}, 32),
    ],
    "Colson Patisserie": [
        ("Butter croissant", "food", "Flaky butter croissant, baked this morning.", {}, 3.75),
        ("Pain au chocolat", "food", "Pastry with dark chocolate.", {}, 4.25),
        ("Almond croissant", "food", "Croissant filled with almond cream.", {}, 4.75),
        ("Lemon tart", "food", "Tart with lemon curd.", {}, 6.5),
        ("Sourdough baguette", "food", "Crusty sourdough baguette.", {}, 4),
        ("Macarons", "food", "Assorted macarons.", {"Box": ["6 pieces", "12 pieces"]}, [15, 28]),
    ],
    "Pet Supplies Plus": [
        ("Dry dog food", "animals", "Dry dog food with chicken.", {"Weight": ["2 kg", "5 kg"]}, [14, 29]),
        ("Dry cat food", "animals", "Dry cat food with salmon.", {"Weight": ["1.5 kg", "4 kg"]}, [12, 26]),
        ("Clumping cat litter", "animals", "Clumping cat litter, 5 kg.", {}, 11),
        ("Dog chew treats", "animals", "Dog chew treats, 200 g.", {}, 7.5),
        ("Dog leash", "animals", "Nylon dog leash.", {"Size": ["S", "M", "L"], "Color": ["Red", "Black"]}, 16),
        ("Cat toy mice", "animals", "Set of 3 toy mice for cats.", {}, 6),
    ],
    "Samsung Service Center": [
        ("USB-C fast charger", "electronics", "25 W USB-C fast charger.", {"Color": ["White", "Black"]}, 19),
        ("USB-C cable", "electronics", "Braided USB-C cable.", {"Length": ["1 m", "2 m"]}, [9, 13]),
        ("Wireless earbuds", "electronics", "Wireless earbuds with a charging case.", {"Color": ["White", "Graphite"]}, 79),
        ("Power bank", "electronics", "Power bank, 10,000 mAh.", {"Color": ["Beige", "Grey"]}, 29),
        ("Wireless charging pad", "electronics", "15 W wireless charging pad.", {}, 35),
        ("USB flash drive", "electronics", "USB flash drive for photos and files.", {"Capacity": ["64 GB", "128 GB"]}, [12, 19]),
    ],
}


def variants(options: dict, price) -> list[tuple[dict, Decimal]]:
    """Every combination of the options (one empty one without options) with its price."""
    first = next(iter(options.values()), [None])
    out = []
    for values in combos(*options.values()):
        p = price[first.index(values[0])] if isinstance(price, list) else price
        out.append((dict(zip(options, values)), Decimal(str(p))))
    return out


def label(values: dict) -> str:
    return " \u00b7 ".join(values.values())


def image(name: str) -> str:
    return f"/products/{re.sub('[^a-z0-9]+', '-', name.lower()).strip('-')}.jpg"


def catalog() -> list[tuple[str, str, str, dict, list[tuple[dict, Decimal]]]]:
    """The products: (name, category, description, options, [(variant values, base price)])."""
    return [(*p[:4], variants(p[3], p[4])) for p in PHARMACY_PRODUCTS + [p for ps in SHOP_PRODUCTS.values() for p in ps]]


def shelves() -> list[tuple[str, str, dict, Decimal, int]]:
    """The shared shelf rows: (shop, product, variant values, price, base quantity)."""
    rows = []
    for shop, products in [(s, PHARMACY_PRODUCTS) for s in PHARMACIES] + list(SHOP_PRODUCTS.items()):
        factor = PHARMACIES.get(shop, Decimal(1))
        for name, category, _, options, price in products:
            for values, p in variants(options, price):
                rows.append((shop, name, values, (p * factor).quantize(Decimal("0.01"), ROUND_HALF_UP),
                             SHOWCASE.get((shop, name, label(values)),
                                          BASE_QUANTITY.get(category, DEFAULT_QUANTITY))))
    return rows
