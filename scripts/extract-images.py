#!/usr/bin/env python3
"""
extract-images.py — engangs-konvertering fra inline base64-bilder i
index.html til ekstern images/-mappe.

Skriptet er idempotent: hvis ingen inline base64-bilder finnes, gjør
det ingenting og returnerer 0.

Bruk:
    python3 scripts/extract-images.py            # utfør konvertering
    python3 scripts/extract-images.py --dry-run  # rapporter uten å skrive
    python3 scripts/extract-images.py --force    # overskriv ikke-tom images/
"""

import argparse
import base64
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"
IMAGES = ROOT / "images"

# Matcher én entry i COLORING_PAGES eller MASK_PAGES:
#   { id: '...', name: '...', [...,] data: 'data:image/<ext>;base64,<b64>' [, ...] }
ENTRY_RE = re.compile(
    r"\{\s*id:\s*'([^']+)'\s*,\s*name:\s*'([^']+)'(.*?)data:\s*'(data:image/(png|jpeg|jpg);base64,([A-Za-z0-9+/=]+))'(.*?)\}",
    re.DOTALL,
)

ID_SAFE_RE = re.compile(r"^[a-zA-Z0-9_-]+$")

# Matcher <img>-tagger i renderColoringGrid / renderMasksGrid:
#   <img src="${page.data}" alt="${page.name}"/>
GALLERY_IMG_RE = re.compile(r'<img src="\$\{page\.data\}" alt="\$\{page\.name\}"\s*/?>')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Rapporter uten å skrive filer")
    parser.add_argument("--force", action="store_true", help="Overskriv eksisterende ikke-tom images/")
    args = parser.parse_args()

    if not INDEX.exists():
        sys.exit(f"FEIL: {INDEX} finnes ikke")

    src = INDEX.read_text(encoding="utf-8")
    matches = list(ENTRY_RE.finditer(src))

    if not matches:
        # Sjekk om ekte base64-strenger finnes (ikke kommentar-eksempler).
        # Ekte: 'data:image/<ext>;base64,<lange b64-tegn>' i en JS-streng.
        real_data = re.search(r"'data:image/[a-z]+;base64,[A-Za-z0-9+/=]{20,}'", src)
        if not real_data:
            print("Ingen inline base64-bilder funnet. Allerede konvertert.")
            return 0
        sys.exit(
            "FEIL: ekte base64-strenger finnes i HTML, men ingen entries matchet regex.\n"
            "Skriptet trenger oppdatering for ny struktur."
        )

    print(f"Fant {len(matches)} bilde-entries.")

    # Pre-validering: id-er er trygge og unike
    ids = [m.group(1) for m in matches]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        sys.exit(f"FEIL: dupliserte id-er: {duplicates}")

    bad_ids = [i for i in ids if not ID_SAFE_RE.match(i)]
    if bad_ids:
        sys.exit(f"FEIL: id-er med ugyldige tegn (kun [a-zA-Z0-9_-] tillatt): {bad_ids}")

    # Pre-validering: alle base64 er dekodbare
    decode_errors = []
    for m in matches:
        try:
            base64.b64decode(m.group(6), validate=True)
        except Exception as e:
            decode_errors.append((m.group(1), str(e)))
    if decode_errors:
        for id_, err in decode_errors:
            print(f"  ADVARSEL: id={id_!r} — base64 dekoder ikke: {err}")
        sys.exit(f"FEIL: {len(decode_errors)} bilde(r) har korrupt base64. Avbryter før noen filer skrives.")

    # Sjekk images/-mappe
    if IMAGES.exists() and any(IMAGES.iterdir()):
        if not args.force:
            sys.exit(
                f"FEIL: {IMAGES}/ finnes og er ikke tom. Bruk --force for å overskrive."
            )
        if not args.dry_run:
            print(f"Tømmer eksisterende {IMAGES}/")
            for child in IMAGES.iterdir():
                if child.is_file():
                    child.unlink()
                else:
                    shutil.rmtree(child)

    if not args.dry_run:
        IMAGES.mkdir(exist_ok=True)

    # Bygg ny HTML i én pass
    new_src_parts = []
    last_end = 0
    written = []

    for m in matches:
        id_, name, _between1, full_data_url, ext_raw, b64data, _between2 = m.groups()
        ext = "jpg" if ext_raw in ("jpeg", "jpg") else "png"
        out_path = IMAGES / f"{id_}.{ext}"
        decoded = base64.b64decode(b64data, validate=True)

        if not args.dry_run:
            out_path.write_bytes(decoded)
        written.append((id_, ext, len(decoded)))

        # Erstatt: behold hele entry-strukturen, men bytt ut data:-URL-en
        new_data_url = f"images/{id_}.{ext}"
        new_entry = m.group(0).replace(full_data_url, new_data_url, 1)

        new_src_parts.append(src[last_end:m.start()])
        new_src_parts.append(new_entry)
        last_end = m.end()

    new_src_parts.append(src[last_end:])
    new_src = "".join(new_src_parts)

    # Legg til loading="lazy" på galleri-<img>-tagger (idempotent)
    new_src, lazy_added = add_lazy_loading(new_src)

    # Sanity: ingen base64-rester
    leftover = new_src.count("data:image/")
    if leftover > 0:
        # Vis hvor de er
        for m in re.finditer(r"data:image/[a-z]+;base64,[A-Za-z0-9+/=]{0,30}", new_src):
            print(f"  ADVARSEL: rest av data:-URL: {m.group(0)[:60]}…")

    # Skriv atomisk
    if not args.dry_run:
        tmp = INDEX.with_suffix(".html.tmp")
        tmp.write_text(new_src, encoding="utf-8")
        tmp.replace(INDEX)

    # Rapport
    total_image_bytes = sum(s for _, _, s in written)
    print()
    print(f"{'(DRY-RUN) ' if args.dry_run else ''}Ferdig:")
    print(f"  {len(written)} bilder {'ville bli' if args.dry_run else ''} skrevet til {IMAGES}/")
    if written:
        png_count = sum(1 for _, e, _ in written if e == "png")
        jpg_count = sum(1 for _, e, _ in written if e == "jpg")
        print(f"    {png_count} PNG, {jpg_count} JPG")
    print(f"  {lazy_added} loading=\"lazy\" {'ville bli' if args.dry_run else ''} lagt til")
    print(f"  index.html: {len(new_src):,} bytes (var {len(src):,})")
    print(f"  images/ total: {total_image_bytes:,} bytes")
    print(f"  base64-rester i HTML: {leftover}")
    return 0


def add_lazy_loading(html):
    """Idempotent: legger loading=\"lazy\" på <img src=\"${page.data}\".../> hvis ikke der allerede."""
    count = 0

    def replacer(match):
        nonlocal count
        s = match.group(0)
        if "loading=" in s:
            return s
        if s.endswith("/>"):
            new = s[:-2].rstrip() + ' loading="lazy"/>'
        else:
            new = s[:-1].rstrip() + ' loading="lazy">'
        count += 1
        return new

    return GALLERY_IMG_RE.sub(replacer, html), count


if __name__ == "__main__":
    sys.exit(main() or 0)
