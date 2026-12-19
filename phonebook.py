"""Телефонная книга: контакты и обмен файлами vCard (.vcf) с Android.

Формат vCard понимают практически все Android-устройства и программы
«Контакты» (Google, Samsung, Xiaomi и т.д.). Импорт поддерживает vCard 2.1
(в том числе quoted-printable и русские кодировки) и 3.0.
"""

from __future__ import annotations

import base64
import quopri
import re
from dataclasses import dataclass, field


@dataclass
class Contact:
    id: int | None = None
    name: str = ""
    phones: list[str] = field(default_factory=list)
    emails: list[str] = field(default_factory=list)
    note: str = ""

    @property
    def title(self) -> str:
        return self.name.strip() or (self.phones[0] if self.phones else "Без имени")

    @property
    def phone_text(self) -> str:
        return ", ".join(self.phones)

    @property
    def email_text(self) -> str:
        return ", ".join(self.emails)

    @property
    def extra_phones(self) -> int:
        return max(0, len(self.phones) - 1)


def _clean_list(values: list[str]) -> list[str]:
    result: list[str] = []
    for value in values:
        value = value.strip()
        if value and value not in result:
            result.append(value)
    return result


def _decode_bytes(raw: bytes, charset: str | None) -> str:
    charsets = [charset, "utf-8", "cp1251"]
    for cs in charsets:
        if not cs:
            continue
        try:
            return raw.decode(cs)
        except (LookupError, UnicodeDecodeError):
            continue
    return raw.decode("utf-8", errors="replace")


_ESCAPE_RE = re.compile(r"\\([\\,;nN])")


def _unescape(value: str) -> str:
    mapping = {"n": "\n", "N": "\n", ",": ",", ";": ";", "\\": "\\"}
    return _ESCAPE_RE.sub(lambda m: mapping.get(m.group(1), m.group(1)), value)


def _escape(value: str) -> str:
    value = value.replace("\\", "\\\\")
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    value = value.replace("\n", "\\n")
    return value.replace(";", "\\;").replace(",", "\\,")


def _unfold(raw: bytes) -> list[bytes]:
    raw = raw.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    result: list[bytes] = []
    for line in raw.split(b"\n"):
        if not line:
            continue
        upper = line.upper()
        if result and line[:1] in (b" ", b"\t"):
            result[-1] += line[1:]
        elif (result and result[-1].endswith(b"=")
              and b"QUOTED-PRINTABLE" in result[-1].upper()):
            result[-1] = result[-1][:-1] + line
        else:
            result.append(line)
    return result


def _parse_line(line: bytes) -> tuple[str, list[str], bytes] | None:
    if b":" not in line:
        return None
    left, value = line.split(b":", 1)
    parts = left.split(b";")
    key = parts[0].decode("ascii", errors="ignore")
    if "." in key:  # группа вида item1.TEL
        key = key.split(".", 1)[1]
    key = key.strip().upper()
    params = [p.decode("ascii", errors="ignore").strip().upper()
              for p in parts[1:]]
    return key, params, value


def _parse_card(lines: list[bytes]) -> Contact:
    name = ""
    phones: list[str] = []
    emails: list[str] = []
    note_parts: list[str] = []
    structured: list[str] = []

    for line in lines:
        parsed = _parse_line(line)
        if not parsed:
            continue
        key, params, value = parsed
        joined = " ".join(params)
        charset = None
        for param in params:
            if param.startswith("CHARSET="):
                charset = param.split("=", 1)[1].strip('"').strip("'")
        if "QUOTED-PRINTABLE" in joined:
            raw_value = quopri.decodestring(value)
        elif "BASE64" in joined:
            try:
                raw_value = base64.b64decode(value, validate=False)
            except Exception:  # noqa: BLE001
                raw_value = value
        else:
            raw_value = value
        raw_text = _decode_bytes(raw_value, charset).strip()
        text = _unescape(raw_text).strip()

        if key == "FN" and text:
            name = text
        elif key == "N" and not structured:
            structured = [_unescape(part) for part in raw_text.split(";")]
        elif key in ("TEL", "TEL;CELL"):
            phone = re.sub(r"^tel:", "", text, flags=re.IGNORECASE).strip()
            if phone:
                phones.append(phone)
        elif key == "EMAIL" and text:
            emails.append(text)
        elif key == "NOTE" and text:
            note_parts.append(text)

    if not name and structured:
        family = structured[0] if len(structured) > 0 else ""
        given = structured[1] if len(structured) > 1 else ""
        middle = structured[2] if len(structured) > 2 else ""
        name = " ".join(p for p in (given, middle, family) if p).strip()

    return Contact(
        name=name,
        phones=_clean_list(phones),
        emails=_clean_list(emails),
        note="\n".join(note_parts).strip(),
    )


def parse_vcards(data: bytes | str) -> list[Contact]:
    """Разбирает один или несколько файлов vCard."""
    raw = data.encode("utf-8") if isinstance(data, str) else data
    if not raw.strip():
        return []

    lines = _unfold(raw)
    contacts: list[Contact] = []
    current: list[bytes] | None = None
    saw_begin = False
    for line in lines:
        upper = line.strip().upper()
        if upper.startswith(b"BEGIN:VCARD"):
            saw_begin = True
            current = []
        elif upper.startswith(b"END:VCARD"):
            if current is not None:
                contact = _parse_card(current)
                if contact.name or contact.phones or contact.emails:
                    contacts.append(contact)
            current = None
        elif current is not None:
            current.append(line)

    if not saw_begin:
        contact = _parse_card(lines)
        if contact.name or contact.phones or contact.emails:
            contacts.append(contact)
    return contacts


def export_vcards(contacts: list[Contact]) -> str:
    """Собирает файл vCard 3.0 (UTF-8), совместимый с Android."""
    blocks: list[str] = []
    for contact in contacts:
        name = _escape(contact.name.strip())
        lines = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{name}", f"N:{name};;;;"]
        for phone in contact.phones:
            lines.append(f"TEL;TYPE=CELL:{_escape(phone)}")
        for email in contact.emails:
            lines.append(f"EMAIL;TYPE=INTERNET:{_escape(email)}")
        if contact.note.strip():
            lines.append(f"NOTE:{_escape(contact.note)}")
        lines.append("END:VCARD")
        blocks.append("\r\n".join(lines))
    return "\r\n".join(blocks) + ("\r\n" if blocks else "")


def save_vcards(path: str, contacts: list[Contact]) -> None:
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(export_vcards(contacts))


def load_vcards(path: str) -> list[Contact]:
    with open(path, "rb") as f:
        return parse_vcards(f.read())
