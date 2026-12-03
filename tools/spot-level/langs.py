"""The language local news, councils and lifeguards write in, per spot-DB country.
Countries missing here are searched in English only."""

_L = {
    "es": (
        "Spanish",
        "Argentina Chile Colombia Costa Rica Cuba Dominican Republic Ecuador El Salvador Guatemala Mexico "
        "Nicaragua Panama Peru Puerto Rico Spain Uruguay Venezuela",
    ),
    "pt": (
        "Portuguese",
        "Angola Brazil Cape Verde Mozambique Portugal Sao Tome and Principe Timor-Leste",
    ),
    "fr": (
        "French",
        "Algeria Benin Cameroon France French Polynesia Gabon Guadeloupe Haiti Ivory Coast Madagascar "
        "Martinique Morocco New Caledonia Réunion Republic of the Congo Saint Barthelemy Saint Martin Senegal "
        "Togo Vanuatu Lebanon",
    ),
    "ja": ("Japanese", "Japan"),
    "he": ("Hebrew", "Israel"),
    "de": ("German", "Germany"),
    "it": ("Italian", "Italy"),
    "nl": ("Dutch", "Netherlands Aruba Curacao"),
    "da": ("Danish", "Denmark Faroe Islands"),
    "sv": ("Swedish", "Sweden"),
    "no": ("Norwegian", "Norway"),
    "is": ("Icelandic", "Iceland"),
    "el": ("Greek", "Greece Cyprus"),
    "tr": ("Turkish", "Turkey"),
    "ko": ("Korean", "South Korea"),
    "zh": ("Chinese", "China Taiwan Hong Kong"),
    "id": ("Indonesian", "Indonesia"),
    "ms": ("Malay", "Malaysia Brunei"),
    "th": ("Thai", "Thailand"),
    "vi": ("Vietnamese", "Vietnam"),
    "si": ("Sinhala", "Sri Lanka"),
    "ru": ("Russian", "Russia"),
    "pl": ("Polish", "Poland"),
    "lt": ("Lithuanian", "Lithuania"),
    "lv": ("Latvian", "Latvia"),
    "et": ("Estonian", "Estonia"),
    "bg": ("Bulgarian", "Bulgaria"),
    "ar": ("Arabic", "Egypt Libya Oman United Arab Emirates"),
    "fa": ("Persian", "Iran"),
    "bn": ("Bengali", "Bangladesh"),
    "ur": ("Urdu", "Pakistan"),
    "my": ("Burmese", "Myanmar"),
    "mt": ("Maltese", "Malta"),
    "sw": ("Swahili", "Tanzania Kenya"),
}
# country names contain spaces: take the multi-word ones out first
_BY = {}
for code, (name, cs) in _L.items():
    rest = cs
    for c in sorted(
        [
            "Costa Rica",
            "Dominican Republic",
            "El Salvador",
            "Puerto Rico",
            "Cape Verde",
            "Sao Tome and Principe",
            "French Polynesia",
            "Ivory Coast",
            "New Caledonia",
            "Republic of the Congo",
            "Saint Barthelemy",
            "Saint Martin",
            "Faroe Islands",
            "South Korea",
            "Hong Kong",
            "Sri Lanka",
            "United Arab Emirates",
        ],
        key=len,
        reverse=True,
    ):
        if c in rest:
            _BY[c] = (code, name)
            rest = rest.replace(c, " ")
    for c in rest.split():
        _BY[c] = (code, name)


def lang_of(country: str) -> tuple[str, str]:
    return _BY.get(country, ("en", "English"))


if __name__ == "__main__":
    for c in [
        "Costa Rica",
        "Japan",
        "Timor-Leste",
        "Sao Tome and Principe",
        "USA",
        "Réunion",
        "Hong Kong",
        "Fiji",
    ]:
        print(c, lang_of(c))
