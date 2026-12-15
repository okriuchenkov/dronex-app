"""Demo content from M1 (docs/handover/m1.md). Coordinates are (lng, lat) inside the service area."""

ADDRESS = ("New York, 34, Worth St.", -74.0066, 40.7178)

# name -> (category, address, lng, lat)
SHOPS = {
    "American Eagle": ("clothes", "Broadway & Liberty St", -74.0094, 40.7095),
    "DXL": ("clothes", "Greenwich St & Rector St", -74.0139, 40.7079),
    "Colson Patisserie": ("food", "Hudson St & Chambers St", -74.0095, 40.7157),
    "Pet Supplies Plus": ("animals", "Canal St & Lafayette St", -73.9995, 40.7197),
    "Meds Pharmacy": ("medicine", "Water St & Fulton St", -74.0045, 40.7075),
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

