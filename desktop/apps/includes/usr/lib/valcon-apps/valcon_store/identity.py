"""Conservative matches for Matjon. Never use an app name to grant access to another app's files."""
import os
import re
import unicodedata


def name(text):
    # Preserve punctuation that may identify a different product (C++, C#, .NET)
    # and qualifiers like Beta, Canary, Studio and version numbers.
    return re.sub(r"[ _-]+", "", unicodedata.normalize("NFC", text).casefold())


def installer(path):
    stem = re.sub(r"(?i)\.(exe|msi|appimage)$", "", os.path.basename(path))
    stem = re.sub(r"\s*\(\d+\)$", "", stem)
    # Some downloaders append a mixed-case tracking code to Setup64.
    # Keep edition identifiers (Beta, Canary, PTB) distinct.
    tag = re.search(r"(?i:setup(?:32|64)?)\[([A-Za-z0-9]{5,12})\]$", stem)
    if tag and sum(c.isupper() for c in tag[1]) >= 2 and any(c.islower() for c in tag[1]) and tag[1].lower() not in {"canary", "nightly", "preview", "stable"}:
        stem = stem[:tag.start(1) - 1]
    stem = re.sub(r"(?i)[ _-]*(?:setup|installer)(?:[ _-]*(?:x?64|x86|amd64|32|v?\d+(?:\.\d+)+))*$", "", stem)
    return name(stem)


def matches(labels, keys, title, key):
    # No prefix matches or recommendations for alternative apps. A shared
    # catalog key is stronger than a display name, even across translations.
    if key and key in keys:
        return True
    label = name(title)
    return len(label) >= 3 and label not in {"app", "setup", "installer", "update", "program", "launcher"} and label in labels
