# masking.py : keeps full card numbers out of storage
# Applied while a file is read, before anything is saved. A card number becomes
# "Card 3 (ends 1234)" and the link back to the number is thrown away. A hash
# would not be safe: with the last four digits known, it is quick to guess.

import re

LONG_NUMBER = re.compile(r"(?<!\d)\d(?:[ -]?\d){11,18}(?!\d)")
SHORTENED = re.compile(r"^\d(?:[.,]\d+)?E\+?\d+$", re.IGNORECASE)      # 4.11111E+15, written by a spreadsheet


# Pure function: the check digit test that every real card number passes.
def passes_luhn(digits):
    doubled = [int(d) * (2 if i % 2 else 1) for i, d in enumerate(reversed(digits))]
    return sum(d - 9 if d > 9 else d for d in doubled) % 10 == 0


# Pure function: text with every likely card number cut down to its last four digits.
def hide_numbers(text):
    def shorten(match):
        digits = re.sub(r"\D", "", match[0])
        return "\u2022\u2022\u2022\u2022 " + digits[-4:] if passes_luhn(digits) else match[0]
    return LONG_NUMBER.sub(shorten, text)


# Pure function: True when a spreadsheet has already destroyed the card number.
def is_shortened(text):
    return bool(SHORTENED.match(text.replace(" ", "")))


# Gives each card one label for the length of one import. The numbers are never kept.
class CardLabels:
    def __init__(self):
        self.labels, self.masked = {}, 0

    # The label for a card value: numbered when it holds a long number, otherwise the value itself.
    def label(self, text):
        found = LONG_NUMBER.search(text)
        if not found:
            return text[:60]
        key = re.sub(r"\D", "", found[0])
        if key not in self.labels:
            self.masked += 1
            self.labels[key] = f"Card {self.masked} (ends {key[-4:]})"
        return self.labels[key]
