#!/usr/bin/env python3
"""Job Hunter sin Docker: un solo programa que sirve la web y ejecuta los trabajos.

    python3 programa.py abrir [--navegador | --sin-navegador]   en su ventana, en el navegador o sin mostrarlo
    python3 programa.py cerrar
    python3 programa.py importar CARPETA [--sustituir]   copia los datos de otra instalación

Con `--escritorio`, `abrir` y `cerrar` muestran los mensajes en ventanas o avisos: lo usan los accesos del menú.

Los datos se guardan en la carpeta de datos de tu usuario, no junto al programa.
"""

import importlib.util
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "runner"))


def carpeta_del_usuario() -> Path:
    if indicada := os.environ.get("JOB_HUNTER_HOME"):
        return Path(indicada)
    if sys.platform == "win32":
        return Path(os.environ["LOCALAPPDATA"]) / "JobHunter"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/JobHunter"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share") / "job-hunter"


CASA = carpeta_del_usuario()
PUERTO = int(os.environ.get("JOB_HUNTER_PUERTO") or 3000)
URL = f"http://jobhunter.localhost:{PUERTO}"  # la que se abre en el navegador
LOCAL = f"http://127.0.0.1:{PUERTO}"
# `sistema` lee estas rutas al importarse, aquí y en los procesos hijos.
os.environ["JOB_HUNTER_DATA_DIR"] = str(CASA / "data")
os.environ["JOB_HUNTER_RUNTIME_DIR"] = str(CASA / "runtime")
os.environ["JOB_HUNTER_API"] = f"http://127.0.0.1:{PUERTO}/api/runner"

from arranque import ErrorDeArranque, esperar, lanzar_aparte, preparar_token, python_con, responde  # noqa: E402
from importar import importar  # noqa: E402
from sistema import DATA, PARADA, RUNTIME, WINDOWS, bloquear, es_root, grupo_propio, matar_arbol, salida_utf8  # noqa: E402
from ventana import CANDADO_VENTANA, abrir_ventana, motor, ventana_abierta  # noqa: E402

CANDADO = RUNTIME / "programa.lock"
CIERRE = RUNTIME / "cerrar"  # su existencia pide al programa que termine
REGISTRO = RUNTIME / "programa.log"
MARCA = RUNTIME / "version"  # qué copia del programa está en marcha
ESTA = f"{(ROOT / 'VERSION').read_text('utf-8').strip()} {ROOT}"
MAX_REGISTRO = 2 * 1024 * 1024
DEPENDENCIAS = ("fastapi", "uvicorn", "weasyprint", "pypdfium2", "PIL")


# --- Órdenes -----------------------------------------------------------------


def en_marcha() -> bool:
    if not CANDADO.exists():
        return False
    with open(CANDADO, "a") as archivo:
        return not bloquear(archivo)


def puerto_ocupado() -> bool:
    for familia, direccion in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(familia, socket.SOCK_STREAM) as s:
                s.settimeout(1)
                if s.connect_ex((direccion, PUERTO)) == 0:
                    return True
        except OSError:  # sin IPv6
            pass
    return False


def carpeta_web() -> Path:
    """La web compilada: junto al programa instalado o, en una copia del código, la de `frontend`."""
    indicada = os.environ.get("JOB_HUNTER_WEB")
    for carpeta in (Path(indicada),) if indicada else (ROOT / "web", ROOT / "frontend" / "dist"):
        if (carpeta / "index.html").is_file():
            return carpeta
    raise ErrorDeArranque("Falta la web compilada. En la carpeta frontend, ejecuta: npm ci && npm run build")


def con_trabajos() -> bool:
    """Si hay algún trabajo en marcha o en cola."""
    estados = ("pendiente", "en_curso", "buscando", "filtrando", "creando_cv", "preparando")
    for ruta in ("search", "tasks", "applications"):
        with urllib.request.urlopen(f"{LOCAL}/api/{ruta}", timeout=5) as respuesta:
            datos = json.load(respuesta)
        elementos = [datos.get("busqueda") or {}] if isinstance(datos, dict) else datos
        if any(e.get("estado") in estados for e in elementos):
            return True
    return False


def cerrar_si_es_otra_version() -> None:
    """Tras actualizar sigue en marcha la versión anterior. Se espera si está trabajando."""
    if not en_marcha() or (MARCA.exists() and MARCA.read_text("utf-8") == ESTA):
        return
    try:
        if con_trabajos():
            return
    except (OSError, ValueError):  # está arrancando o cerrándose
        return
    cerrar()


def abrir(donde: str = "ventana", escritorio: bool = False) -> None:
    if es_root():
        raise ErrorDeArranque("Utiliza tu usuario normal, sin sudo.")
    cerrar_si_es_otra_version()
    if not en_marcha():
        if puerto_ocupado():
            raise ErrorDeArranque(
                f"Otro programa utiliza el puerto {PUERTO}. Si es la versión con Docker de Job Hunter, detenla primero."
            )
        carpeta_web()
        preparar_token()
        python = con_salida(sys.executable)
        if not all(importlib.util.find_spec(d) for d in DEPENDENCIAS):
            if escritorio and not (RUNTIME / "venv" / "instalado.txt").exists():
                notificar("Preparando el primer arranque. Puede tardar unos minutos.")
            python = python_con(ROOT / "backend/requirements.txt", ROOT / "runner/requirements.txt")
        CIERRE.unlink(missing_ok=True)
        if REGISTRO.exists() and REGISTRO.stat().st_size > MAX_REGISTRO:
            REGISTRO.replace(REGISTRO.with_suffix(".anterior.log"))
        proceso = lanzar_aparte([str(python), str(ROOT / "programa.py"), "servir"], REGISTRO)
        if not esperar(lambda: proceso.poll() is not None or responde(LOCAL), 60) or proceso.poll() is not None:
            raise ErrorDeArranque(f"Job Hunter no ha podido arrancar. El motivo está en {REGISTRO}")
    elif not esperar(lambda: responde(LOCAL), 30):
        raise ErrorDeArranque(f"Job Hunter está en marcha, pero no responde en {URL}. Revisa {REGISTRO}")
    print(f"Job Hunter disponible en {URL}")
    if donde == "ventana" and motor():
        lanzar_aparte([str(con_salida(sys.executable)), str(ROOT / "programa.py"), "ventana"], REGISTRO)
    elif donde:
        webbrowser.open(URL)


def con_salida(python: str) -> Path:
    """pythonw.exe no tiene salida, y el registro se perdería."""
    return Path(python).with_name("python.exe") if WINDOWS else Path(python)


def ventana() -> None:
    """Muestra la ventana y, al cerrarla, cierra el programa cuando no queden trabajos. Lo lanza `abrir`."""
    with open(CANDADO_VENTANA, "a") as candado:
        primera = bloquear(candado)
        proceso = abrir_ventana(motor() or "", URL)
        if not primera:  # se añade al navegador de la que ya está abierta, que es la que decide
            return
        while proceso.poll() is None:
            if not en_marcha():
                matar_arbol(proceso)
                return
            time.sleep(0.5)
    segundos = 0
    while en_marcha() and not ventana_abierta():
        try:
            if segundos % 5 == 0 and not con_trabajos():
                cerrar()
                return
        except (OSError, ValueError):  # se está cerrando
            pass
        if segundos == 0:
            notificar("Hay trabajos en curso. Job Hunter se cerrará cuando terminen.")
        segundos += 1
        time.sleep(1)


def cerrar() -> None:
    if en_marcha():
        CIERRE.touch()
        if not esperar(lambda: not en_marcha(), 60):
            raise ErrorDeArranque(f"Job Hunter no se cierra. Revisa {REGISTRO}")
        esperar(lambda: not ventana_abierta(), 15)  # en Windows, retiene archivos del programa
    print("Job Hunter cerrado.")


def importar_datos(carpeta: str, sustituir: bool) -> None:
    if en_marcha():
        raise ErrorDeArranque("Cierra Job Hunter antes de importar datos.")
    total, anterior = importar(Path(carpeta), DATA, sustituir)
    print(f"Datos importados: {total} archivos en {DATA}")
    if anterior:
        print(f"Los datos que había están en {anterior}")


# --- El programa -------------------------------------------------------------


def preparar_entorno() -> None:
    """Rutas que faltan según cómo se abra el programa y dónde se instale."""
    # Desde el menú del escritorio no siempre se lee la configuración del terminal, que es
    # donde suelen añadirse las carpetas en las que se instalan Claude Code y Codex.
    casa = Path.home()
    habituales = [casa / ".local/bin", casa / ".npm-global/bin", casa / ".bun/bin", casa / ".local/share/mise/shims", casa / ".volta/bin"]
    habituales += sorted(casa.glob(".nvm/versions/node/*/bin"), reverse=True)
    if WINDOWS:
        habituales = [
            casa / ".local/bin",
            Path(os.environ["LOCALAPPDATA"]) / "Microsoft/WinGet/Links",
            Path(os.environ["APPDATA"]) / "npm",
        ]
    elif sys.platform == "darwin":
        habituales += [Path("/opt/homebrew/bin"), Path("/usr/local/bin")]
    actuales = os.environ.get("PATH", "").split(os.pathsep)
    os.environ["PATH"] = os.pathsep.join(actuales + [str(c) for c in habituales if str(c) not in actuales])

    if WINDOWS and "WEASYPRINT_DLL_DIRECTORIES" not in os.environ:  # Pango, incluido con el programa
        if biblioteca := next((ROOT / "pango").rglob("libgobject-2.0-0.dll"), None):
            os.environ["WEASYPRINT_DLL_DIRECTORIES"] = str(biblioteca.parent)


def lanzar_ejecutor() -> subprocess.Popen:
    # La entrada queda abierta mientras viva este proceso: si desaparece, el ejecutor termina.
    orden = [sys.executable, str(ROOT / "runner" / "worker.py"), "--con-padre"]
    return subprocess.Popen(orden, stdin=subprocess.PIPE, **grupo_propio())


def servir() -> int:
    """Web y ejecutor hasta que se pida el cierre. Lo lanza `abrir`, con la salida en el registro."""
    with open(CANDADO, "a") as candado:
        if not esperar(lambda: bloquear(candado), 3):
            print("Job Hunter ya está en marcha.", file=sys.stderr)
            return 1
        MARCA.write_text(ESTA, "utf-8")
        preparar_entorno()
        sys.path.insert(0, str(ROOT / "backend"))
        import uvicorn
        from app.archivos import Conflicto
        from app.main import create_app
        from app.web import servir_web

        DATA.mkdir(mode=0o700, parents=True, exist_ok=True)

        def importar_aqui(carpeta: Path) -> None:
            try:
                importar(carpeta, DATA)
            except (ErrorDeArranque, OSError) as exc:
                raise Conflicto(str(exc)) from exc

        app = create_app(DATA, preparar_token(), PUERTO, importar_aqui, webbrowser.open)
        servir_web(app, carpeta_web())
        servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PUERTO, access_log=False))
        # Fuera del hilo principal, uvicorn no captura las señales: el orden del cierre se decide aquí.
        hilo = threading.Thread(target=servidor.run, daemon=True)
        hilo.start()
        if not esperar(lambda: servidor.started or not hilo.is_alive(), 30) or not servidor.started:
            return 1

        cierre = threading.Event()
        for senal in (signal.SIGTERM, signal.SIGINT):
            signal.signal(senal, lambda *_: cierre.set())
        ejecutor = lanzar_ejecutor()
        try:
            while hilo.is_alive() and not cierre.wait(0.5) and not CIERRE.exists():
                if ejecutor.poll() is not None:
                    print(f"El ejecutor terminó con código {ejecutor.returncode}. Se inicia otra vez.", flush=True)
                    cierre.wait(5)
                    ejecutor = lanzar_ejecutor()
        finally:
            # Primero el ejecutor: aún necesita la web para comunicar que el trabajo se interrumpe.
            PARADA.touch()
            try:
                ejecutor.wait(timeout=30)
            except subprocess.TimeoutExpired:
                matar_arbol(ejecutor)
            servidor.should_exit = True
            hilo.join(timeout=10)
            CIERRE.unlink(missing_ok=True)
            PARADA.unlink(missing_ok=True)
    return 0


def notificar(mensaje: str) -> None:
    """Aviso del escritorio. En Windows no hace falta: no hay que instalar nada en el primer arranque."""
    if programa := shutil.which("notify-send"):
        subprocess.run([programa, "--icon=job-hunter", "--app-name=Job Hunter", "Job Hunter", mensaje], check=False)


def avisar(mensaje: str, escritorio: bool) -> None:
    """Muestra el error también cuando se abre desde un acceso del menú, sin terminal."""
    if escritorio and WINDOWS:
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, mensaje, "Job Hunter", 0x10)
    elif escritorio:
        notificar(mensaje)
    if sys.stderr:
        print(f"ERROR: {mensaje}", file=sys.stderr)


def main() -> int:
    if sys.stdout and sys.stderr:
        salida_utf8()
    else:  # pythonw.exe, sin terminal
        sys.stdout = open(os.devnull, "w", encoding="utf-8")
    orden, *opciones = sys.argv[1:] or ["abrir"]
    if escritorio := "--escritorio" in opciones:
        opciones.remove("--escritorio")
    try:
        if orden == "abrir" and opciones in ([], ["--navegador"], ["--sin-navegador"]):
            abrir({"--navegador": "navegador", "--sin-navegador": ""}.get("".join(opciones), "ventana"), escritorio)
        elif orden == "cerrar" and not opciones:
            cerrar()
            if escritorio:
                notificar("Job Hunter está cerrado.")
        elif orden == "importar" and opciones and set(opciones[1:]) <= {"--sustituir"}:
            importar_datos(opciones[0], sustituir=len(opciones) > 1)
        elif orden == "ventana" and not opciones:
            ventana()
        elif orden == "servir" and not opciones:
            return servir()
        else:
            print(__doc__)
            return 2
    except ErrorDeArranque as exc:
        avisar(str(exc), escritorio)
        return 1
    except OSError as exc:
        avisar(f"No se pudo completar la operación: {exc}", escritorio)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
