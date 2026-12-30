#!/usr/bin/env python3
"""Builds lexicon-en-us.txt, the pronunciations three Drive Mode voices need.

  build_lexicon.py <out-file>

Sources, both with licences that allow commercial use, pinned by commit and
checked by SHA-256:
  - Misaki's US dictionaries (Apache-2.0)
  - CMUdict (BSD style)

espeak-ng is not used, and no word or pronunciation is copied from the
sherpa-onnx file of the same name, whose origin is unclear. The voices were
trained on phones written the way espeak-ng writes them, so the sources are
respelled into that notation by the rules below.

Python 3.9+, no third-party packages. The same sources give the same bytes.
"""
import hashlib
import json
import re
import sys
import urllib.request
from pathlib import Path

MISAKI = "https://raw.githubusercontent.com/hexgrad/misaki/fba1236595f2d2bf21d414ba6e57d25256afada3"
CMUDICT = "https://raw.githubusercontent.com/cmusphinx/cmudict/74790861f652b15e4ac49015a90074ad62a27690"
SOURCES = {
    "gold": (f"{MISAKI}/misaki/data/us_gold.json", "dc414872a49a28ae6c141463d502fd945f3b2fde040484fdc47d00cc4612686f"),
    "silver": (f"{MISAKI}/misaki/data/us_silver.json", "de8f67be911bb6c659187b4a65fd966b6a30e56350e0f790d763210b053ac475"),
    "cmudict": (f"{CMUDICT}/cmudict.dict", "81917843c7f44ce2b094ac63873c2c7a4cf802040792c455ba3ca406891c3d22"),
    "cmudict_license": (f"{CMUDICT}/LICENSE", "bd4ce8e44170a5f9f481310ca85c51de3c4f851a65e679b40e603b143bd3542a"),
}

STRESS = "ˈˌ"
# Misaki's own symbols count as one vowel each: A I O W Y are diphthongs.
VOWELS = "AIOWYaeiouæɐɑɔəɚɛɜɪʊʌᵊᵻ"
WORD = re.compile(r"[a-z]+(?:['-][a-z]+)*|'[a-z]+")

ARPABET = {
    "AA": "ɑ", "AE": "æ", "AH": "ʌ", "AO": "ɔ", "AW": "W", "AY": "I",
    "B": "b", "CH": "ʧ", "D": "d", "DH": "ð", "EH": "ɛ", "ER": "ɜɹ",
    "EY": "A", "F": "f", "G": "ɡ", "HH": "h", "IH": "ɪ", "IY": "i",
    "JH": "ʤ", "K": "k", "L": "l", "M": "m", "N": "n", "NG": "ŋ",
    "OW": "O", "OY": "Y", "P": "p", "R": "ɹ", "S": "s", "SH": "ʃ",
    "T": "t", "TH": "θ", "UH": "ʊ", "UW": "u", "V": "v", "W": "w",
    "Y": "j", "Z": "z", "ZH": "ʒ",
}

# Words whose sound in a sentence is not the one a dictionary gives.
SPOKEN = {"a": "ɐ", "the": "ðə", "an": "æn", "i": "I", "i'm": "Im"}


def from_cmudict(phones):
    """CMUdict's ARPABET in Misaki's notation."""
    out = ""
    for phone in phones:
        name, stress = phone.rstrip("012"), phone[-1]
        symbol = ARPABET[name]
        if name == "AH" and stress == "0":
            symbol = "ə"
        elif name == "ER" and stress == "0":
            symbol = "əɹ"
        out += {"1": "ˈ", "2": "ˌ"}.get(stress, "") + symbol
    out = out.replace("nk", "ŋk")
    # An American t between a vowel and an unstressed vowel is a flap.
    out = re.sub(rf"(?<=[{VOWELS}ɹ])t(?=[{VOWELS}])", "ɾ", out)
    # The endings of "wanted" and "boxes".
    return re.sub(r"(?<=[tdɾ])ɪd$|(?<=[szʃʒʤʧ])ɪz$", lambda m: "ᵻ" + m[0][-1], out)


def respell(ps):
    """Misaki's phones as espeak-ng would write them."""
    ps = re.sub("^ə", "ɐ", ps)
    ps = re.sub("ᵊ", "ə", ps)
    ps = ps.replace("ʔən", "ʔn\u0329").replace("ʔn", "ʔn\u0329").replace("\u0329\u0329", "\u0329")
    ps = re.sub(rf"əɹ(?=[{VOWELS}{STRESS}])", "ɚɹ", ps)
    ps = re.sub("əɹ", "ɚ", ps)
    ps = ps.replace("jəl", "jʊl")
    ps = ps.replace("ɜɹ", "ɜː")
    ps = re.sub("ɔ(?![fsŋθ])", "ɔː", ps).replace("ɑ", "ɑː").replace("u", "uː")
    # "iː" when stressed or closed by a consonant, "i" at the end ("city",
    # "cities") and before a vowel ("idea").
    ps = re.sub(rf"i(?=[^{VOWELS}{STRESS}])(?!(?<![{STRESS}]i)z$)", "iː", ps)
    ps = re.sub(rf"(?<=[{STRESS}])i(?![ː{VOWELS}])", "iː", ps)
    for one, two in {"A": "eɪ", "I": "aɪ", "O": "oʊ", "W": "aʊ", "Y": "ɔɪ", "ʤ": "dʒ", "ʧ": "tʃ"}.items():
        ps = ps.replace(one, two)
    return ps


def add_s(ps):
    if ps[-1] in "ptkfθ":
        return ps + "s"
    return ps + ("ᵻz" if ps[-1] in "szʃʒʤʧ" else "z")


def misaki_words(data):
    """Lower-case spelling to phones. A word written small wins over the same
    letters as a name or an abbreviation ("us" over "US")."""
    words = {}
    for key in sorted(data, key=lambda k: (k != k.lower(), k)):
        value = data[key]
        if isinstance(value, dict):
            value = value.get("DEFAULT")
        word = key.lower().replace("’", "'")
        if value and WORD.fullmatch(word):
            words.setdefault(word, value)
    return words


def cmudict_words(text):
    words = {}
    for line in text.splitlines():
        word, *phones = line.split("#")[0].split()
        # "word(2)" is a second way to say it.
        if WORD.fullmatch(word):
            words.setdefault(word, from_cmudict(phones))
    return words


def build(sources):
    gold = misaki_words(json.loads(sources["gold"]))
    silver = misaki_words(json.loads(sources["silver"]))
    cmudict = cmudict_words(sources["cmudict"])
    misaki = {**silver, **gold}
    words = {**cmudict, **misaki, **SPOKEN}
    # A word that is not in the file is not spoken at all. The words both
    # sources have, the common ones, also get their "'s" form.
    for word, ps in list(words.items()):
        if len(word) > 1 and "'" not in word and word in cmudict and word in misaki:
            words.setdefault(word + "'s", add_s(ps))
    return {word: respell(ps) for word, ps in words.items()}


def header(count, cmudict_license):
    lines = [
        "Lexicon: word || space-separated phones",
        f"{count} words. Built by scripts/build_lexicon.py in scomm-public/static-assets",
        "from these sources, respelled:",
        "",
        "Misaki, https://github.com/hexgrad/misaki, Apache License 2.0",
        "(http://www.apache.org/licenses/LICENSE-2.0). Changed: phones respelled.",
        "",
        "CMUdict, https://github.com/cmusphinx/cmudict:",
        *cmudict_license.strip().splitlines(),
    ]
    return "".join(f"# {line}".rstrip() + "\n" for line in lines)


def fetch(url, sha256):
    with urllib.request.urlopen(url, timeout=120) as response:
        data = response.read()
    actual = hashlib.sha256(data).hexdigest()
    if actual != sha256:
        raise SystemExit(f"[ERROR] {url}: sha256 {actual}, expected {sha256}")
    return data.decode("utf-8")


def write(path):
    sources = {name: fetch(*source) for name, source in SOURCES.items()}
    words = build(sources)
    body = "".join(f"{word} || {' '.join(words[word])}\n" for word in sorted(words))
    text = header(len(words), sources["cmudict_license"]) + body
    Path(path).write_bytes(text.encode("utf-8"))
    print(f"[OK] wrote {len(words)} words, {len(text.encode('utf-8'))} bytes")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    write(sys.argv[1])
