"""One money and date format for PDFs, exports and messages (audit V1-01, V1-24, F5-04).

House format in every language: `178 000,00 DA` (no-break space between thousands and before DA, comma
for decimals). The frontend `formatMoney` in src/lib/format.js produces the same string; both are checked
against tests/fixtures/money_format.json.
"""
from decimal import ROUND_HALF_UP, Decimal

NBSP = ' '
CENT = Decimal('0.01')


def to_cents(value):
    """Decimal rounded half-up to 2 places (the rounding used for every stored amount)."""
    return Decimal(str(value or 0)).quantize(CENT, rounding=ROUND_HALF_UP)


def group(whole):
    out = []
    while whole:
        out.insert(0, whole[-3:])
        whole = whole[:-3]
    return NBSP.join(out) or '0'


def money(value, currency='DA'):
    q = to_cents(value)
    sign = '-' if q < 0 else ''
    whole, frac = f'{abs(q):.2f}'.split('.')
    text = f'{sign}{group(whole)},{frac}'
    return f'{text}{NBSP}{currency}' if currency else text


def money_compact(value, currency='DA'):
    """Dashboard cards: `1,4 M DA`, `365 K DA`, `951 DA`. Same rule as `money(v, {compact: true})` in the UI."""
    q = to_cents(value)
    sign = '-' if q < 0 else ''
    v = abs(q)
    half = lambda x: int(x.quantize(Decimal(1), rounding=ROUND_HALF_UP))  # noqa: E731
    if v < 1000:
        text = group(str(half(v)))
    else:
        # 999 600 rounds to 1 000 K, so pick the unit after rounding.
        unit, size = ('K', Decimal(1000)) if half(v / 1000) < 1000 else ('M', Decimal(1000000))
        tenths = half(v * 10 / size)
        if tenths >= 100:
            text = f'{group(str(half(v / size)))}{NBSP}{unit}'
        else:
            whole, dec = divmod(tenths, 10)
            text = f"{whole}{',' + str(dec) if dec else ''}{NBSP}{unit}"
    return f'{sign}{text}{NBSP}{currency}' if currency else f'{sign}{text}'


def day(value):
    return value.strftime('%d/%m/%Y') if value else ''


CURRENCY_WORDS = {
    'fr': ('dinar algérien', 'dinars algériens', 'centime', 'centimes', 'et'),
    'en': ('Algerian dinar', 'Algerian dinars', 'centime', 'centimes', 'and'),
    'ar': ('دينار جزائري', 'دينار جزائري', 'سنتيم', 'سنتيم', 'و'),
}


def amount_in_words(value, lang='fr'):
    """`1250.50` → 'mille deux cent cinquante dinars algériens et cinquante centimes'."""
    from num2words import num2words
    lang = lang if lang in CURRENCY_WORDS else 'fr'
    one, many, cent, cents, joiner = CURRENCY_WORDS[lang]
    q = to_cents(value)
    whole = int(q)
    frac = int((q - whole) * 100)
    text = f"{num2words(whole, lang=lang)} {one if whole == 1 else many}"
    if frac:
        text += f" {joiner} {num2words(frac, lang=lang)} {cent if frac == 1 else cents}"
    return text
