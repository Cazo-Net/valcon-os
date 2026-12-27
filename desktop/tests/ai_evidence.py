"""Keep the image test's existing list of checks and distinguish incomplete runs."""
import json
import os
import tempfile


def save(folder, checks):
    target = folder / "results.json"
    stream = tempfile.NamedTemporaryFile("w", dir=folder, delete=False)
    try:
        with stream:
            json.dump(checks, stream, indent=2)
            stream.write("\n")
        os.replace(stream.name, target)
    finally:
        try:
            os.unlink(stream.name)
        except FileNotFoundError:
            pass


def begin(folder, look_only):
    mode = "desktop appearance only" if look_only else "full assistant"
    save(folder, [{"check": "Test finished", "passed": None, "detail": f"{mode} run incomplete"}])


def exit_status(checks):
    if any(c["passed"] is False for c in checks):
        return 1
    if not checks or any(c["passed"] is not True for c in checks):
        return 2
    return 0
