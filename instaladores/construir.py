#!/usr/bin/env python3
"""Construye los instaladores en `instaladores/salida`.

    python3 instaladores/construir.py [deb] [arch] [windows]     sin nada, los tres

Necesita Docker, npm, ImageMagick y, para el de Windows, uv.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
ROOT = AQUI.parent
SALIDA = AQUI / "salida"
TRABAJO = AQUI / ".trabajo"
DESCARGAS = AQUI / ".descargas"
VERSION = (ROOT / "VERSION").read_text().strip()
IMAGEN = "job-hunter-constructor"
PROGRAMA = ("VERSION", "README.md", "programa.py", "backend/app", "backend/requirements.txt", "prompts", "runner")
# Versiones y huellas fijas: si el archivo cambia en origen, la construcción se detiene.
PYTHON = (
    "https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip",
    "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38",
)
WEASYPRINT = (
    "https://github.com/Kozea/WeasyPrint/releases/download/v70.0/weasyprint-windows-onedir.zip",
    "ab1151f210b4e6bb7aa7a79e91a67e8ddb760094c107bfda55241b6aaefe7d53",
)


def ejecutar(*orden: object, **extra) -> None:
    subprocess.run([str(o) for o in orden], check=True, **extra)


def descargar(url: str, huella: str) -> Path:
    DESCARGAS.mkdir(exist_ok=True)
    ruta = DESCARGAS / url.rsplit("/", 1)[1]
    if not ruta.exists():
        print(f"Descargando {url}")
        urllib.request.urlretrieve(url, ruta)
    if hashlib.sha256(ruta.read_bytes()).hexdigest() != huella:
        ruta.unlink()
        raise SystemExit(f"La huella de {url} no es la esperada.")
    return ruta


def copiar_programa(destino: Path) -> None:
    """Lo que hace falta para usarlo, sin tests ni archivos ignorados por git, y la web compilada."""
    orden = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", *PROGRAMA]
    lista = subprocess.run(orden, cwd=ROOT, capture_output=True, check=True).stdout
    for nombre in filter(None, lista.decode().split("\0")):
        if "/tests/" in nombre:
            continue
        (destino / nombre).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / nombre, destino / nombre)
    shutil.copytree(ROOT / "frontend/dist", destino / "web")


def icono(destino: Path, lado: str) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    opciones = ["-define", "icon:auto-resize=256,64,48,32,16"] if destino.suffix == ".ico" else []
    ejecutar("magick", ROOT / "marca/job_hunter_logo_mascot_only.png", "-resize", f"{lado}x{lado}", "-strip", *opciones, destino)


def tamano_kb(carpeta: Path) -> int:
    return sum(a.stat().st_size for a in carpeta.rglob("*") if a.is_file()) // 1024


def plantilla(nombre: str, destino: Path, **valores: object) -> None:
    texto = (AQUI / "linux" / nombre).read_text("utf-8")
    for clave, valor in valores.items():
        texto = texto.replace(f"@{clave}@", str(valor))
    destino.write_text(texto, "utf-8", newline="\n")


def arbol_linux(raiz: Path) -> None:
    copiar_programa(raiz / "usr/share/job-hunter")
    for lado in ("64", "128", "256"):
        icono(raiz / f"usr/share/icons/hicolor/{lado}x{lado}/apps/job-hunter.png", lado)
    (raiz / "usr/bin").mkdir(parents=True)
    shutil.copyfile(AQUI / "linux/job-hunter", raiz / "usr/bin/job-hunter")
    (raiz / "usr/share/applications").mkdir()
    for nombre in ("job-hunter.desktop", "job-hunter-cerrar.desktop"):
        shutil.copyfile(AQUI / "linux" / nombre, raiz / "usr/share/applications" / nombre)
    for ruta in raiz.rglob("*"):  # iguales sea cual sea la configuración de quien construye
        ruta.chmod(0o755 if ruta.is_dir() or ruta.parent.name == "bin" else 0o644)


def en_contenedor(carpeta: Path, *orden: str, sistema: str = "debian") -> None:
    imagen = f"{IMAGEN}:{sistema}"
    ejecutar("docker", "build", "--quiet", "--target", sistema, "--tag", imagen, "-f", AQUI / "Dockerfile", AQUI / "linux", stdout=subprocess.DEVNULL)
    usuario = f"{os.getuid()}:{os.getgid()}"
    ejecutar("docker", "run", "--rm", "--network=none", "--user", usuario, "-e", "HOME=/tmp", "-v", f"{carpeta}:/trabajo", "-w", "/trabajo", imagen, *orden)


def deb() -> None:
    carpeta = TRABAJO / "deb"
    raiz = carpeta / "paquete"
    arbol_linux(raiz)
    control = raiz / "DEBIAN"
    tamano = tamano_kb(raiz)
    control.mkdir()
    plantilla("control", control / "control", VERSION=VERSION, TAMANO=tamano)
    plantilla("prerm", control / "prerm")
    raiz.chmod(0o755)
    control.chmod(0o755)
    (control / "prerm").chmod(0o755)
    nombre = f"job-hunter_{VERSION}_all.deb"
    en_contenedor(carpeta, "dpkg-deb", "--root-owner-group", "--build", "paquete", nombre)
    shutil.move(carpeta / nombre, SALIDA / nombre)


def arch() -> None:
    carpeta = TRABAJO / "arch"
    arbol_linux(carpeta / "arbol")
    plantilla("PKGBUILD", carpeta / "PKGBUILD", VERSION=VERSION)
    plantilla("job-hunter.install", carpeta / "job-hunter.install")
    en_contenedor(carpeta, "env", "PACKAGER=Job Hunter <job-hunter@localhost>", "makepkg", "--nodeps", sistema="arch")
    for paquete in carpeta.glob("*.pkg.tar.zst"):
        shutil.move(paquete, SALIDA / paquete.name)


def windows() -> None:
    carpeta = TRABAJO / "windows"
    arbol = carpeta / "arbol"
    copiar_programa(arbol)
    icono(arbol / "job-hunter.ico", "256")

    python = arbol / "python"
    with zipfile.ZipFile(descargar(*PYTHON)) as archivo:
        archivo.extractall(python)
    # Esta edición de Python solo busca módulos en las rutas de este archivo.
    rutas = ("python313.zip", ".", "Lib\\site-packages", "..\\runner", "..\\backend")
    (python / "python313._pth").write_text("\r\n".join(rutas) + "\r\n", "ascii", newline="")
    ejecutar(
        "uv", "pip", "install", "--quiet", "--target", python / "Lib/site-packages",
        "--python-platform", "x86_64-pc-windows-msvc", "--python-version", "3.13", "--only-binary", ":all:",
        "-r", ROOT / "backend/requirements.txt", "-r", ROOT / "runner/requirements.txt",
    )  # fmt: skip

    shutil.rmtree(python / "Lib/site-packages/bin")  # órdenes de terminal, con rutas de este equipo

    origen = "onedir/weasyprint/_internal/"
    with zipfile.ZipFile(descargar(*WEASYPRINT)) as archivo:
        for nombre in archivo.namelist():
            relativo = nombre.removeprefix(origen)
            # Solo Pango y lo que necesita: lo demás es otra copia de Python.
            if nombre.startswith(origen) and (relativo.startswith("etc/fonts/") or relativo.startswith("lib") or relativo == "zlib1.dll"):
                if nombre.endswith("/"):
                    continue
                (arbol / "pango" / relativo).parent.mkdir(parents=True, exist_ok=True)
                (arbol / "pango" / relativo).write_bytes(archivo.read(nombre))
        (arbol / "pango/LICENCIA-WeasyPrint.txt").write_bytes(archivo.read("LICENSE"))

    # Con marca de orden de bytes, makensis reconoce la codificación.
    (carpeta / "job-hunter.nsi").write_text((AQUI / "windows/job-hunter.nsi").read_text("utf-8"), "utf-8-sig")
    nombre = f"JobHunter-{VERSION}-instalar.exe"
    en_contenedor(
        carpeta, "makensis", "-V2", f"-DVERSION={VERSION}", "-DARBOL=arbol", f"-DSALIDA={nombre}",
        f"-DTAMANO={tamano_kb(arbol)}", "job-hunter.nsi",
    )  # fmt: skip
    shutil.move(carpeta / nombre, SALIDA / nombre)


def main() -> None:
    tipos = {"deb": deb, "arch": arch, "windows": windows}
    elegidos = sys.argv[1:] or list(tipos)
    if not set(elegidos) <= tipos.keys():
        raise SystemExit(__doc__)
    os.umask(0o022)
    ejecutar("npm", "ci", "--silent", cwd=ROOT / "frontend")
    ejecutar("npm", "run", "build", "--silent", cwd=ROOT / "frontend")
    SALIDA.mkdir(exist_ok=True)
    shutil.rmtree(TRABAJO, ignore_errors=True)
    for tipo in elegidos:
        print(f"== {tipo}")
        tipos[tipo]()
    shutil.rmtree(TRABAJO)
    for archivo in sorted(SALIDA.iterdir()):
        print(f"{archivo}  {archivo.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
