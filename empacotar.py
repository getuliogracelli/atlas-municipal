"""Gera o ZIP instalável em dist/ (python empacotar.py)."""
import re
import zipfile
from pathlib import Path

raiz = Path(__file__).resolve().parent
fonte = raiz / "atlas_municipal"
versao = re.search(r"^version=(.+)$", (fonte / "metadata.txt").read_text("utf-8"), re.M)[1].strip()
destino = raiz / "dist" / f"atlas_municipal-{versao}.zip"
destino.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
    for a in sorted(fonte.rglob("*")):
        if a.is_file() and "__pycache__" not in a.parts:
            z.write(a, a.relative_to(raiz).as_posix())
print(destino)
