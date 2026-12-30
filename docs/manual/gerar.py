"""Gera atlas_municipal/manual.pdf a partir de manual.html, com o Edge ou o Chrome (python docs/manual/gerar.py)."""
import datetime as dt
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

aqui = Path(__file__).resolve().parent
plugin = aqui.parents[1] / "atlas_municipal"
versao = re.search(r"^version=(.+)$", (plugin / "metadata.txt").read_text("utf-8"), re.M)[1].strip()
pagina = (aqui / "manual.html").read_text("utf-8")
for marca, valor in (("{versao}", versao), ("{ano}", str(dt.date.today().year)),
                     ("{geo}", (aqui / "img" / "geo.json").read_text("utf-8"))):
    pagina = pagina.replace(marca, valor)
navegador = next(n for n in (
    shutil.which("msedge"), shutil.which("chromium"), shutil.which("google-chrome"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Google\Chrome\Application\chrome.exe") if n and os.path.exists(n))
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as perfil:
    pronta = aqui / "_pronto.html"  # ao lado das imagens
    pronta.write_text(pagina, "utf-8")
    try:
        subprocess.run([navegador, "--headless=new", "--disable-gpu", f"--user-data-dir={perfil}",
                        "--no-pdf-header-footer", "--generate-pdf-document-outline",
                        f"--print-to-pdf={plugin / 'manual.pdf'}", pronta.as_uri()], check=True, timeout=90)
    finally:
        pronta.unlink()
print(plugin / "manual.pdf")
