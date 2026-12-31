# sample.py : a made-up month of card payments at a small Johannesburg shop
# It goes through the same import as a real file. Always the same, and it holds
# four planted problems plus some large but honest purchases, so there is
# something to decide on.

import csv
import io
import random
from datetime import datetime, timedelta

NAME = "Sample: corner shop, November 2026"
START = datetime(2026, 11, 1)
PRICES = {"Groceries": 140, "Airtime": 45, "Hardware": 260, "Coffee": 38}
COLUMNS = ["Receipt", "Date", "Card number", "Amount", "Category", "Till"]


# Pure function: (moment, card, amount, category) for a month of ordinary trade.
def ordinary(rng, cards):
    for day in range(30):
        for _ in range(rng.randint(22, 38)):
            category = rng.choices(list(PRICES), [5, 3, 1, 4])[0]
            moment = START + timedelta(days=day, hours=rng.triangular(7, 19, 12), seconds=rng.randint(0, 59))
            yield moment, rng.choice(cards), round(PRICES[category] * rng.lognormvariate(0, .45), 2), category


# Pure function: the planted problems, then honest purchases that look odd.
def unusual(rng, cards):
    def at(day, hour, minute, second=0):
        return START + timedelta(days=day - 1, hours=hour, minutes=minute, seconds=second)
    thief, slow, spender, twice = (f"53{rng.randrange(10 ** 13, 10 ** 14)}" for _ in range(4))
    fraud = [(at(6, 15, 2, i * 21), thief, round(rng.uniform(5, 25), 2), "Airtime") for i in range(9)] + [(at(6, 15, 9), thief, 2850.0, "Hardware")]
    fraud += [(at(14, 11, 10 + i, i * 7 % 60), slow, round(rng.uniform(10, 30), 2), "Airtime") for i in range(9)]
    fraud += [(at(21, 18, 41), spender, 4999.0, "Hardware")]
    fraud += [(at(day, 12, 30, s), twice, 312.4, "Groceries") for day, s in ((25, 5), (25, 48))]
    honest = [(at(9, 10, 15), cards[3], 2890.0, "Hardware"), (at(18, 9, 40), cards[11], 3240.0, "Hardware"), (at(27, 13, 5), cards[20], 1460.0, "Groceries")]
    honest += [(at(12, 16, 20 + i, 11 * i), cards[7], 38.0 + i, "Coffee") for i in range(7)]
    return fraud + honest


# Pure function: the sample as CSV text.
def build(seed=4):
    rng = random.Random(seed)
    cards = [f"41{rng.randrange(10 ** 13, 10 ** 14)}" for _ in range(140)]
    rows = sorted([*ordinary(rng, cards), *unusual(rng, cards)])
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(COLUMNS)
    for n, (moment, card, amount, category) in enumerate(rows, start=1001):
        writer.writerow([f"R{n}", moment.strftime("%d/%m/%Y %H:%M:%S"), card, f"{amount:.2f}", category, "Till 1"])
    return out.getvalue()
