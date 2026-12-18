"""The backend and the web app name the same alerts and attention reasons, with texts in both languages."""

import re
from pathlib import Path
from typing import get_args

from app.alert_messages import ATTENTION_REASONS, MESSAGES
from app.models import AttentionReason

LOCALES = Path(__file__).resolve().parents[2] / "frontend" / "src" / "i18n" / "locales"


def catalog_keys(language: str) -> set[str]:
    text = "".join(p.read_text("utf-8") for p in (LOCALES / language).glob("*.ts") if not p.name.startswith("server"))
    return set(re.findall(r"^\s*'([\w.]+)':", text, re.MULTILINE))


def reason_codes() -> set[str]:
    codes: set[str] = set()
    for part in get_args(AttentionReason):
        codes.update(get_args(part) or (part,))
    return codes


def test_every_alert_kind_has_both_languages_in_the_backend_and_the_web_app():
    for kind, texts in MESSAGES.items():
        assert texts.get("en") and texts.get("es"), kind
        for language in ("en", "es"):
            assert f"alerts.{kind}" in catalog_keys(language), (kind, language)


def test_alert_placeholders_match_between_the_backend_and_the_web_app():
    for language in ("en", "es"):
        text = "".join(p.read_text("utf-8") for p in (LOCALES / language).glob("*.ts"))
        for kind, texts in MESSAGES.items():
            found = re.search(rf"'alerts\.{kind}':\s*'([^']*)'", text)
            assert found, (kind, language)
            assert set(re.findall(r"\{(\w+)\}", found.group(1))) == set(re.findall(r"\{(\w+)\}", texts[language]))


def test_every_attention_reason_has_texts_everywhere():
    codes = reason_codes()
    assert codes == set(ATTENTION_REASONS)
    for language in ("en", "es"):
        keys = catalog_keys(language)
        assert {c for c in codes if f"attentionReason.{c}" not in keys} == set(), language


def test_spanish_addresses_the_person_with_tu():
    formal = re.compile(r"\b(usted|ustedes|elija|seleccione|indique|complételo|desmarque|consulte|espere|compruebe)\b", re.I)
    spanish = [p.read_text("utf-8") for p in (LOCALES / "es").glob("*.ts")]
    spanish += [t["es"] for t in MESSAGES.values()] + [t[1] for t in ATTENTION_REASONS.values()]
    assert [m.group(0) for text in spanish for m in formal.finditer(text)] == []


def test_new_catalog_groups_have_every_key_in_spanish():
    """Spanish is a partial catalog, so a missing key would silently show English. The older groups keep a few
    language-neutral keys (product names, "CV") on purpose; the groups below have none."""
    for group in ("batch", "alerts", "tour", "aiChoice", "collapse"):
        keys = [
            set(re.findall(r"^\s*'([\w.]+)':", (LOCALES / language / f"{group}.ts").read_text("utf-8"), re.MULTILINE))
            for language in ("en", "es")
        ]
        assert keys[0] == keys[1], (group, keys[0] ^ keys[1])
