#!/usr/bin/env python3
#
# pihole-peek-gui — a desktop front end for pihole-peek.py.
# https://github.com/nightwatch75/pihole-peek
# SPDX-License-Identifier: MIT
#
# It reports nothing of its own. It builds a command line, runs pihole-peek.py
# and shows what that wrote, so the bytes in the window are the bytes a shell
# redirect would have saved. Tkinter only, which every supported Python has:
# bundled on Windows and macOS, one package away on Linux.

import os
import queue
import shlex
import subprocess
import sys
import tempfile
import threading
import webbrowser
from datetime import datetime

try:
    import tkinter as tk
    from tkinter import filedialog, font, messagebox, ttk
except ImportError:
    sys.stderr.write(
        "pihole-peek-gui: this Python has no tkinter.\n"
        "  Arch:          sudo pacman -S tk\n"
        "  Debian/Ubuntu: sudo apt install python3-tk\n"
        "  Fedora:        sudo dnf install python3-tkinter\n"
        "  macOS/Windows: use a python.org build, which bundles it\n")
    sys.exit(1)

SELF_DIR = os.path.dirname(os.path.realpath(os.path.abspath(__file__)))
CLI = os.path.join(SELF_DIR, "pihole-peek.py")

# The formats and the status sets are the words the command line takes, so they
# are never translated: what the box shows is what the flag receives.
FORMATS = ["count", "list", "csv", "json", "html", "raw"]
STATUS_SETS = ["all", "blocked", "allowed", "cached"]
SUFFIX = {"count": ".txt", "list": ".txt", "csv": ".csv",
          "json": ".json", "html": ".html", "raw": ".json"}

# A report of a week is about 350 kB. The text widget takes that, but there is
# no reason to draw a megabyte of raw json: keep every byte, show the head.
PREVIEW_LIMIT = 400000

# Windows opens a console for every child process unless it is told not to.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0


# --------------------------------------------------------------------------
# What the window says. English is the reference: a key missing anywhere else
# falls back to it, so a half finished translation shows English words rather
# than the key. Every entry with a % in it keeps the same placeholders, in the
# same order, as the English one.
# --------------------------------------------------------------------------
LANGUAGES = [("en", "English"), ("it", "Italiano"), ("de", "Deutsch"),
             ("fr", "Français"), ("es", "Español")]

STRINGS = {
    "en": {
        "language": "Language",
        "box_pihole": "Pi-hole", "box_client": "Client",
        "box_window": "Time window", "box_report": "Report",
        "address": "Address", "password": "Password", "totp": "2FA code",
        "insecure": "Accept a self-signed certificate",
        "every_client": "Every client", "only": "Only", "list_button": "List",
        "alias": "Alias", "names": "Show names instead of addresses",
        "last": "Last", "hours": "hours", "from": "From", "to": "to",
        "date_hint": "YYYY-MM-DD HH:MM, or empty for now",
        "format": "Format", "status": "Status", "domain": "Domain",
        "top": "Top", "page_size": "Page size",
        "run": "Run", "stop": "Stop", "save_as": "Save as…",
        "open_browser": "Open in browser", "copy": "Copy",
        "same_command": "Same command:",
        "ready": "Ready.",
        "copied": "Command copied to the clipboard.",
        "reading": "Reading the Pi-hole…",
        "asking_clients": "Asking the Pi-hole which clients it knows…",
        "stopped": "Stopped.",
        "clients_known": "The Pi-hole knows %d clients.",
        "clients_failed": "Could not list the clients.",
        "done": "Done in %.1f s — %s, %s.",
        "no_match": "No query matches the filters.",
        "exited": "pihole-peek.py exited with %d.",
        "written": "Written to %s",
        "opened": "Opened %s in the browser.",
        "clipped": "… shown up to here. Save the file to get all of it.",
        "no_address": "No Pi-hole address.",
        "cannot_write": "Cannot write %s: %s",
        "save_title": "Save the report",
    },
    "it": {
        "language": "Lingua",
        "box_pihole": "Pi-hole", "box_client": "Client",
        "box_window": "Intervallo di tempo", "box_report": "Rapporto",
        "address": "Indirizzo", "password": "Password", "totp": "Codice 2FA",
        "insecure": "Accetta un certificato autofirmato",
        "every_client": "Tutti i client", "only": "Solo", "list_button": "Elenca",
        "alias": "Alias", "names": "Mostra i nomi invece degli indirizzi",
        "last": "Ultime", "hours": "ore", "from": "Da", "to": "a",
        "date_hint": "YYYY-MM-DD HH:MM, oppure vuoto per adesso",
        "format": "Formato", "status": "Stato", "domain": "Dominio",
        "top": "Primi", "page_size": "Dimensione pagina",
        "run": "Esegui", "stop": "Ferma", "save_as": "Salva come…",
        "open_browser": "Apri nel browser", "copy": "Copia",
        "same_command": "Stesso comando:",
        "ready": "Pronto.",
        "copied": "Comando copiato negli appunti.",
        "reading": "Lettura del Pi-hole…",
        "asking_clients": "Chiedo al Pi-hole quali client conosce…",
        "stopped": "Fermato.",
        "clients_known": "Il Pi-hole conosce %d client.",
        "clients_failed": "Non riesco a elencare i client.",
        "done": "Fatto in %.1f s — %s, %s.",
        "no_match": "Nessuna query corrisponde ai filtri.",
        "exited": "pihole-peek.py è uscito con %d.",
        "written": "Scritto in %s",
        "opened": "Aperto %s nel browser.",
        "clipped": "… mostrato fino a qui. Salva il file per averlo tutto.",
        "no_address": "Nessun indirizzo del Pi-hole.",
        "cannot_write": "Non posso scrivere %s: %s",
        "save_title": "Salva il rapporto",
    },
    "de": {
        "language": "Sprache",
        "box_pihole": "Pi-hole", "box_client": "Client",
        "box_window": "Zeitfenster", "box_report": "Bericht",
        "address": "Adresse", "password": "Passwort", "totp": "2FA-Code",
        "insecure": "Selbstsigniertes Zertifikat akzeptieren",
        "every_client": "Alle Clients", "only": "Nur", "list_button": "Auflisten",
        "alias": "Alias", "names": "Namen statt Adressen anzeigen",
        "last": "Letzte", "hours": "Stunden", "from": "Von", "to": "bis",
        "date_hint": "YYYY-MM-DD HH:MM, oder leer für jetzt",
        "format": "Format", "status": "Status", "domain": "Domain",
        "top": "Top", "page_size": "Seitengröße",
        "run": "Starten", "stop": "Stoppen", "save_as": "Speichern unter…",
        "open_browser": "Im Browser öffnen", "copy": "Kopieren",
        "same_command": "Gleicher Befehl:",
        "ready": "Bereit.",
        "copied": "Befehl in die Zwischenablage kopiert.",
        "reading": "Pi-hole wird gelesen…",
        "asking_clients": "Pi-hole wird nach den bekannten Clients gefragt…",
        "stopped": "Gestoppt.",
        "clients_known": "Der Pi-hole kennt %d Clients.",
        "clients_failed": "Die Clients konnten nicht aufgelistet werden.",
        "done": "Fertig in %.1f s — %s, %s.",
        "no_match": "Keine Abfrage entspricht den Filtern.",
        "exited": "pihole-peek.py endete mit %d.",
        "written": "Geschrieben nach %s",
        "opened": "%s im Browser geöffnet.",
        "clipped": "… bis hierher angezeigt. Zum Ganzen die Datei speichern.",
        "no_address": "Keine Pi-hole-Adresse.",
        "cannot_write": "%s kann nicht geschrieben werden: %s",
        "save_title": "Bericht speichern",
    },
    "fr": {
        "language": "Langue",
        "box_pihole": "Pi-hole", "box_client": "Client",
        "box_window": "Période", "box_report": "Rapport",
        "address": "Adresse", "password": "Mot de passe", "totp": "Code 2FA",
        "insecure": "Accepter un certificat auto-signé",
        "every_client": "Tous les clients", "only": "Seulement",
        "list_button": "Lister",
        "alias": "Alias", "names": "Afficher les noms au lieu des adresses",
        "last": "Dernières", "hours": "heures", "from": "De", "to": "à",
        "date_hint": "YYYY-MM-DD HH:MM, ou vide pour maintenant",
        "format": "Format", "status": "Statut", "domain": "Domaine",
        "top": "Top", "page_size": "Taille de page",
        "run": "Exécuter", "stop": "Arrêter", "save_as": "Enregistrer sous…",
        "open_browser": "Ouvrir dans le navigateur", "copy": "Copier",
        "same_command": "Même commande :",
        "ready": "Prêt.",
        "copied": "Commande copiée dans le presse-papiers.",
        "reading": "Lecture du Pi-hole…",
        "asking_clients": "Demande au Pi-hole quels clients il connaît…",
        "stopped": "Arrêté.",
        "clients_known": "Le Pi-hole connaît %d clients.",
        "clients_failed": "Impossible de lister les clients.",
        "done": "Terminé en %.1f s — %s, %s.",
        "no_match": "Aucune requête ne correspond aux filtres.",
        "exited": "pihole-peek.py s'est terminé avec %d.",
        "written": "Écrit dans %s",
        "opened": "%s ouvert dans le navigateur.",
        "clipped": "… affiché jusqu'ici. Enregistrez le fichier pour tout avoir.",
        "no_address": "Aucune adresse Pi-hole.",
        "cannot_write": "Impossible d'écrire %s : %s",
        "save_title": "Enregistrer le rapport",
    },
    "es": {
        "language": "Idioma",
        "box_pihole": "Pi-hole", "box_client": "Cliente",
        "box_window": "Periodo", "box_report": "Informe",
        "address": "Dirección", "password": "Contraseña", "totp": "Código 2FA",
        "insecure": "Aceptar un certificado autofirmado",
        "every_client": "Todos los clientes", "only": "Solo",
        "list_button": "Listar",
        "alias": "Alias", "names": "Mostrar los nombres en vez de las direcciones",
        "last": "Últimas", "hours": "horas", "from": "Desde", "to": "hasta",
        "date_hint": "YYYY-MM-DD HH:MM, o vacío para ahora",
        "format": "Formato", "status": "Estado", "domain": "Dominio",
        "top": "Primeros", "page_size": "Tamaño de página",
        "run": "Ejecutar", "stop": "Detener", "save_as": "Guardar como…",
        "open_browser": "Abrir en el navegador", "copy": "Copiar",
        "same_command": "Mismo comando:",
        "ready": "Listo.",
        "copied": "Comando copiado al portapapeles.",
        "reading": "Leyendo el Pi-hole…",
        "asking_clients": "Preguntando al Pi-hole qué clientes conoce…",
        "stopped": "Detenido.",
        "clients_known": "El Pi-hole conoce %d clientes.",
        "clients_failed": "No se han podido listar los clientes.",
        "done": "Hecho en %.1f s — %s, %s.",
        "no_match": "Ninguna consulta coincide con los filtros.",
        "exited": "pihole-peek.py ha terminado con %d.",
        "written": "Escrito en %s",
        "opened": "%s abierto en el navegador.",
        "clipped": "… mostrado hasta aquí. Guarde el fichero para tenerlo todo.",
        "no_address": "Ninguna dirección de Pi-hole.",
        "cannot_write": "No se puede escribir %s: %s",
        "save_title": "Guardar el informe",
    },
}

# Windows names a locale in English ("German_Germany"), the others in the tag.
LOCALE_NAMES = {"english": "en", "italian": "it", "german": "de",
                "french": "fr", "spanish": "es"}


def detect_language():
    """The language to start in: the setting, then the system, then English."""
    want = os.environ.get("PIHOLE_PEEK_LANG", "").strip().lower()[:2]
    if want in STRINGS:
        return want
    for var in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
        # LANGUAGE is a priority list, "de:fr:en": the first one translated wins
        for tag in os.environ.get(var, "").split(":"):
            code = tag.split(".")[0].split("@")[0].split("_")[0].lower()
            if code in STRINGS:
                return code
    try:
        import locale
        for probe in ("getlocale", "getdefaultlocale"):
            try:
                tag = (getattr(locale, probe)() or (None,))[0] or ""
            except Exception:
                continue
            head = tag.split("_")[0].lower()
            if head in STRINGS:
                return head
            if head in LOCALE_NAMES:
                return LOCALE_NAMES[head]
    except Exception:
        pass
    return "en"


def child_env(password):
    """The environment for the CLI. The password goes here, never in argv."""
    env = dict(os.environ)
    if password:
        env["PIHOLE_PASSWORD"] = password
    else:
        env.pop("PIHOLE_PASSWORD", None)
    return env


def run_cli(argv, password=None, timeout=None):
    """Run pihole-peek.py once. Returns (exit code, stdout bytes, stderr text)."""
    p = subprocess.run([sys.executable, CLI] + argv,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       env=child_env(password), timeout=timeout,
                       creationflags=NO_WINDOW)
    return p.returncode, p.stdout, p.stderr.decode("utf-8", "replace")


def cli_defaults():
    """Read the config file the way the CLI reads it, for the initial form.

    The CLI is imported for its parser only, so the two never disagree about
    what a config line means. If that fails the form simply starts empty.
    """
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("pihole_peek_cli", CLI)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        path = os.environ.get("PIHOLE_PEEK_CONFIG") or os.path.join(SELF_DIR, "config")
        cfg = mod.read_config(path) if os.path.isfile(path) else {}
    except Exception:
        cfg = {}

    def setting(name, default=""):
        return os.environ.get(name) or cfg.get(name) or default

    return {
        "url": setting("PIHOLE_URL"),
        "client": setting("PIHOLE_CLIENT"),
        "alias": setting("PIHOLE_ALIAS"),
        "password": setting("PIHOLE_PASSWORD"),
        "status": setting("PIHOLE_STATUS", "all"),
        "hours": setting("PIHOLE_HOURS", "24"),
        "format": setting("PIHOLE_FORMAT", "count"),
        "insecure": setting("PIHOLE_INSECURE", "0") == "1",
        "client_names": setting("PIHOLE_CLIENT_NAMES", "0") == "1",
        "page_size": setting("PIHOLE_PAGE_SIZE", "10000"),
        "categories": setting("PIHOLE_PEEK_CATEGORIES"),
    }


class App(ttk.Frame):
    def __init__(self, master, defaults, version, lang=None):
        ttk.Frame.__init__(self, master, padding=10)
        self.grid(row=0, column=0, sticky="nsew")
        master.columnconfigure(0, weight=1)
        master.rowconfigure(0, weight=1)

        self.version = version
        self.lang = lang or detect_language()
        self.labels = []           # (widget, option, key), relabelled on demand
        self.note = ("ready", ())  # the status line, kept so it can be redrawn
        self.output = b""          # what the last run wrote, untouched
        self.out_format = "count"  # the format it was written in
        self.started = datetime.now()
        self.worker = None
        self.proc = None
        self.events = queue.Queue()

        self._make_vars(defaults)
        self._make_widgets()
        self._sync()
        self.after(100, self._drain)

    # --------------------------------------------------------------- words
    def tr(self, key, *args):
        text = STRINGS.get(self.lang, {}).get(key) or STRINGS["en"].get(key, key)
        return text % args if args else text

    def label(self, widget, key, option="text"):
        """Set an option from the string table, and remember it for later."""
        self.labels.append((widget, option, key))
        widget.configure(**{option: self.tr(key)})
        return widget

    def set_note(self, key, *args):
        self.note = (key, args)
        self.v_note.set(self.tr(key, *args))

    def retranslate(self, *_):
        code = self.v_lang.get()
        for c, name in LANGUAGES:
            if name == code or c == code:
                self.lang = c
                break
        for widget, option, key in self.labels:
            widget.configure(**{option: self.tr(key)})
        self.v_note.set(self.tr(self.note[0], *self.note[1]))

    # ---------------------------------------------------------------- state
    def _make_vars(self, d):
        s, b = tk.StringVar, tk.BooleanVar
        self.v_url = s(value=d["url"])
        self.v_password = s(value=d["password"])
        self.v_totp = s()
        self.v_insecure = b(value=d["insecure"])
        self.v_scope = s(value="one" if d["client"] else "all")
        self.v_client = s(value=d["client"])
        self.v_alias = s(value=d["alias"])
        self.v_names = b(value=d["client_names"])
        self.v_window = s(value="hours")
        self.v_hours = s(value=d["hours"])
        self.v_since = s()
        self.v_until = s()
        self.v_status = s(value=d["status"])
        self.v_domain = s()
        self.v_top = s(value="0")
        self.v_page = s(value=d["page_size"])
        self.v_categories = s(value=d["categories"])
        self.v_format = s(value=d["format"] if d["format"] in FORMATS else "count")
        self.v_command = s()
        self.v_note = s()
        self.v_lang = s(value=dict(LANGUAGES)[self.lang])

        for v in (self.v_url, self.v_scope, self.v_client, self.v_alias,
                  self.v_names, self.v_window, self.v_hours, self.v_since,
                  self.v_until, self.v_status, self.v_domain, self.v_top,
                  self.v_page, self.v_categories, self.v_format,
                  self.v_insecure, self.v_totp):
            v.trace_add("write", lambda *_: self._sync())
        self.v_lang.trace_add("write", self.retranslate)

    # -------------------------------------------------------------- widgets
    def _make_widgets(self):
        self.columnconfigure(0, weight=1)
        self.rowconfigure(5, weight=1)

        head = ttk.Frame(self)
        head.grid(row=0, column=0, sticky="ew")
        picker = ttk.Combobox(head, textvariable=self.v_lang, state="readonly",
                              width=11, values=[n for _, n in LANGUAGES])
        picker.pack(side="right")
        self.label(ttk.Label(head), "language").pack(side="right", padx=(0, 6))

        form = ttk.Frame(self)
        form.grid(row=1, column=0, sticky="ew", pady=(8, 0))
        form.columnconfigure(0, weight=1, uniform="col")
        form.columnconfigure(1, weight=1, uniform="col")

        self._box_pihole(form).grid(row=0, column=0, sticky="nsew", padx=(0, 5))
        self._box_client(form).grid(row=0, column=1, sticky="nsew", padx=(5, 0))
        self._box_window(form).grid(row=1, column=0, sticky="nsew", pady=(8, 0), padx=(0, 5))
        self._box_report(form).grid(row=1, column=1, sticky="nsew", pady=(8, 0), padx=(5, 0))

        bar = ttk.Frame(self)
        bar.grid(row=2, column=0, sticky="ew", pady=(10, 0))
        self.b_run = self.label(ttk.Button(bar, command=self.run), "run")
        self.b_run.pack(side="left")
        self.b_stop = self.label(ttk.Button(bar, command=self.stop, state="disabled"), "stop")
        self.b_stop.pack(side="left", padx=(6, 0))
        self.b_save = self.label(ttk.Button(bar, command=self.save, state="disabled"), "save_as")
        self.b_save.pack(side="left", padx=(6, 0))
        self.b_open = self.label(
            ttk.Button(bar, command=self.open_browser, state="disabled"), "open_browser")
        self.b_open.pack(side="left", padx=(6, 0))
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=120)
        self.progress.pack(side="right")

        cmd = ttk.Frame(self)
        cmd.grid(row=3, column=0, sticky="ew", pady=(10, 0))
        cmd.columnconfigure(1, weight=1)
        self.label(ttk.Label(cmd), "same_command").grid(row=0, column=0, sticky="w")
        ttk.Entry(cmd, textvariable=self.v_command, state="readonly").grid(
            row=0, column=1, sticky="ew", padx=(6, 6))
        self.label(ttk.Button(cmd, command=self.copy_command), "copy").grid(row=0, column=2)

        ttk.Separator(self).grid(row=4, column=0, sticky="ew", pady=8)

        pane = ttk.Frame(self)
        pane.grid(row=5, column=0, sticky="nsew")
        pane.columnconfigure(0, weight=1)
        pane.rowconfigure(0, weight=1)
        self.text = tk.Text(pane, wrap="none", height=12, undo=False,
                            font=font.nametofont("TkFixedFont"))
        self.text.grid(row=0, column=0, sticky="nsew")
        ys = ttk.Scrollbar(pane, orient="vertical", command=self.text.yview)
        ys.grid(row=0, column=1, sticky="ns")
        xs = ttk.Scrollbar(pane, orient="horizontal", command=self.text.xview)
        xs.grid(row=1, column=0, sticky="ew")
        self.text.configure(yscrollcommand=ys.set, xscrollcommand=xs.set,
                            state="disabled")

        ttk.Label(self, textvariable=self.v_note, anchor="w").grid(
            row=6, column=0, sticky="ew", pady=(8, 0))
        self.set_note("ready")

    def _box_pihole(self, parent):
        f = self.label(ttk.LabelFrame(parent, padding=8), "box_pihole")
        f.columnconfigure(1, weight=1)
        self.label(ttk.Label(f), "address").grid(row=0, column=0, sticky="w")
        ttk.Entry(f, textvariable=self.v_url).grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.label(ttk.Label(f), "password").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(f, textvariable=self.v_password, show="•").grid(
            row=1, column=1, sticky="ew", padx=(6, 0), pady=(6, 0))
        self.label(ttk.Label(f), "totp").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(f, textvariable=self.v_totp, width=10).grid(
            row=2, column=1, sticky="w", padx=(6, 0), pady=(6, 0))
        self.label(ttk.Checkbutton(f, variable=self.v_insecure), "insecure").grid(
            row=3, column=0, columnspan=2, sticky="w", pady=(6, 0))
        return f

    def _box_client(self, parent):
        f = self.label(ttk.LabelFrame(parent, padding=8), "box_client")
        f.columnconfigure(1, weight=1)
        self.label(ttk.Radiobutton(f, variable=self.v_scope, value="all"),
                   "every_client").grid(row=0, column=0, columnspan=3, sticky="w")
        self.label(ttk.Radiobutton(f, variable=self.v_scope, value="one"),
                   "only").grid(row=1, column=0, sticky="w", pady=(4, 0))
        self.cb_client = ttk.Combobox(f, textvariable=self.v_client)
        self.cb_client.grid(row=1, column=1, sticky="ew", padx=(6, 6), pady=(4, 0))
        self.b_list = self.label(ttk.Button(f, command=self.list_clients), "list_button")
        self.b_list.grid(row=1, column=2, pady=(4, 0))
        self.label(ttk.Label(f), "alias").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.e_alias = ttk.Entry(f, textvariable=self.v_alias)
        self.e_alias.grid(row=2, column=1, columnspan=2, sticky="ew",
                          padx=(6, 0), pady=(6, 0))
        self.label(ttk.Checkbutton(f, variable=self.v_names), "names").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(6, 0))
        return f

    def _box_window(self, parent):
        f = self.label(ttk.LabelFrame(parent, padding=8), "box_window")
        f.columnconfigure(2, weight=1)
        self.label(ttk.Radiobutton(f, variable=self.v_window, value="hours"),
                   "last").grid(row=0, column=0, sticky="w")
        self.sp_hours = ttk.Spinbox(f, from_=1, to=8760, width=6, textvariable=self.v_hours)
        self.sp_hours.grid(row=0, column=1, sticky="w", padx=(6, 6))
        self.label(ttk.Label(f), "hours").grid(row=0, column=2, sticky="w")
        self.label(ttk.Radiobutton(f, variable=self.v_window, value="range"),
                   "from").grid(row=1, column=0, sticky="w", pady=(6, 0))
        self.e_since = ttk.Entry(f, textvariable=self.v_since)
        self.e_since.grid(row=1, column=1, columnspan=2, sticky="ew",
                          padx=(6, 0), pady=(6, 0))
        self.label(ttk.Label(f), "to").grid(row=2, column=0, sticky="w", pady=(6, 0))
        self.e_until = ttk.Entry(f, textvariable=self.v_until)
        self.e_until.grid(row=2, column=1, columnspan=2, sticky="ew",
                          padx=(6, 0), pady=(6, 0))
        self.label(ttk.Label(f, foreground="grey"), "date_hint").grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(4, 0))
        return f

    def _box_report(self, parent):
        f = self.label(ttk.LabelFrame(parent, padding=8), "box_report")
        f.columnconfigure(1, weight=1)
        self.label(ttk.Label(f), "format").grid(row=0, column=0, sticky="w")
        ttk.Combobox(f, textvariable=self.v_format, values=FORMATS,
                     state="readonly", width=8).grid(row=0, column=1, sticky="w", padx=(6, 0))
        self.label(ttk.Label(f), "status").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Combobox(f, textvariable=self.v_status, values=STATUS_SETS).grid(
            row=1, column=1, sticky="ew", padx=(6, 0), pady=(6, 0))
        self.label(ttk.Label(f), "domain").grid(row=2, column=0, sticky="w", pady=(6, 0))
        ttk.Entry(f, textvariable=self.v_domain).grid(
            row=2, column=1, sticky="ew", padx=(6, 0), pady=(6, 0))
        row = ttk.Frame(f)
        row.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.label(ttk.Label(row), "top").pack(side="left")
        ttk.Spinbox(row, from_=0, to=100000, width=7, textvariable=self.v_top).pack(
            side="left", padx=(6, 12))
        self.label(ttk.Label(row), "page_size").pack(side="left")
        ttk.Spinbox(row, from_=1, to=10000, width=8, textvariable=self.v_page).pack(
            side="left", padx=(6, 0))
        return f

    # ------------------------------------------------------- the command line
    def argv(self):
        """The flags for one run. Everything the form shows is sent, so the
        config file can never quietly add a client or a status of its own."""
        a = ["-u", self.v_url.get().strip()]
        if self.v_scope.get() == "one" and self.v_client.get().strip():
            a += ["-c", self.v_client.get().strip()]
            if self.v_alias.get().strip() and self.v_format.get() == "html":
                a += ["-A", self.v_alias.get().strip()]
        else:
            a += ["-a"]
        if self.v_names.get():
            a += ["--client-names"]
        if self.v_window.get() == "range":
            if self.v_since.get().strip():
                a += ["--since", self.v_since.get().strip()]
            if self.v_until.get().strip():
                a += ["--until", self.v_until.get().strip()]
        else:
            a += ["-t", self.v_hours.get().strip() or "24"]
        a += ["-s", self.v_status.get().strip() or "all"]
        if self.v_domain.get().strip():
            a += ["-d", self.v_domain.get().strip()]
        if (self.v_top.get().strip() or "0") != "0":
            a += ["-n", self.v_top.get().strip()]
        if (self.v_page.get().strip() or "10000") != "10000":
            a += ["--page-size", self.v_page.get().strip()]
        if self.v_categories.get().strip():
            a += ["--categories", self.v_categories.get().strip()]
        if self.v_insecure.get():
            a += ["-k"]
        if self.v_totp.get().strip():
            a += ["--totp", self.v_totp.get().strip()]
        a += ["-f", self.v_format.get()]
        return a

    def _sync(self):
        """Keep the form honest: grey out what the flags would refuse anyway."""
        one = self.v_scope.get() == "one"
        self.cb_client.configure(state="normal" if one else "disabled")
        self.e_alias.configure(
            state="normal" if one and self.v_format.get() == "html" else "disabled")
        by_hours = self.v_window.get() == "hours"
        self.sp_hours.configure(state="normal" if by_hours else "disabled")
        for w in (self.e_since, self.e_until):
            w.configure(state="disabled" if by_hours else "normal")

        shown = ["pihole-peek.py"] + self.argv()
        if os.name == "nt":
            self.v_command.set(subprocess.list2cmdline(shown))
        else:
            self.v_command.set(" ".join(shlex.quote(x) for x in shown))

    def copy_command(self):
        self.clipboard_clear()
        self.clipboard_append(self.v_command.get())
        self.set_note("copied")

    # ------------------------------------------------------------ running it
    def _busy(self, on, key=None):
        state = "disabled" if on else "normal"
        self.b_run.configure(state=state)
        self.b_list.configure(state=state)
        self.b_stop.configure(state="normal" if on else "disabled")
        if on:
            self.progress.start(12)
            if key:
                self.set_note(key)
        else:
            self.progress.stop()

    def _spawn(self, kind, argv):
        if self.worker and self.worker.is_alive():
            return
        password = self.v_password.get()

        def work():
            try:
                proc = subprocess.Popen(
                    [sys.executable, CLI] + argv,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                    env=child_env(password), creationflags=NO_WINDOW)
                self.proc = proc
                out, err = proc.communicate()
                self.events.put((kind, proc.returncode, out,
                                 err.decode("utf-8", "replace")))
            except Exception as e:
                self.events.put((kind, -1, b"", "%s: %s" % (type(e).__name__, e)))
            finally:
                self.proc = None

        self.worker = threading.Thread(target=work, daemon=True)
        self.worker.start()

    def run(self):
        if not self.v_url.get().strip():
            messagebox.showerror("pihole-peek", self.tr("no_address"))
            return
        self.out_format = self.v_format.get()
        self.started = datetime.now()
        self._busy(True, "reading")
        self._spawn("report", self.argv())

    def list_clients(self):
        if not self.v_url.get().strip():
            messagebox.showerror("pihole-peek", self.tr("no_address"))
            return
        a = ["-u", self.v_url.get().strip(), "--list-clients"]
        if self.v_insecure.get():
            a += ["-k"]
        if self.v_totp.get().strip():
            a += ["--totp", self.v_totp.get().strip()]
        self._busy(True, "asking_clients")
        self._spawn("clients", a)

    def stop(self):
        p = self.proc
        if p and p.poll() is None:
            p.terminate()
            self.set_note("stopped")

    # -------------------------------------------------------------- results
    def _drain(self):
        try:
            while True:
                kind, code, out, err = self.events.get_nowait()
                self._busy(False)
                if kind == "clients":
                    self._got_clients(code, out, err)
                else:
                    self._got_report(code, out, err)
        except queue.Empty:
            pass
        self.after(100, self._drain)

    def _got_clients(self, code, out, err):
        if code != 0:
            self._show_text(err or "pihole-peek.py exited with %d" % code)
            self.set_note("clients_failed")
            return
        names = []
        for line in out.decode("utf-8", "replace").splitlines()[1:]:
            parts = line.split()
            if parts:
                names.append(parts[0])
        self.cb_client.configure(values=names)
        self.v_scope.set("one")
        self.set_note("clients_known", len(names))
        self._show_text(out.decode("utf-8", "replace"))

    def _got_report(self, code, out, err):
        self.output = out
        took = (datetime.now() - self.started).total_seconds()
        body = out.decode("utf-8", "replace")
        if err:
            body = body + ("\n" if body and not body.endswith("\n") else "") + err
        self._show_text(body)

        has = code == 0 and bool(out)
        self.b_save.configure(state="normal" if has else "disabled")
        self.b_open.configure(
            state="normal" if has and self.out_format == "html" else "disabled")

        if code == 0:
            self.set_note("done", took, self.out_format, _size(len(out)))
        elif code == 2:
            self.set_note("no_match")
        else:
            self.set_note("exited", code)

    def _show_text(self, body):
        if len(body) > PREVIEW_LIMIT:
            body = body[:PREVIEW_LIMIT] + "\n\n" + self.tr("clipped") + "\n"
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.insert("1.0", body)
        self.text.configure(state="disabled")
        self.text.see("1.0")

    # ------------------------------------------------------------- the file
    def _suggested_name(self):
        who = self.v_client.get().strip() if self.v_scope.get() == "one" else "all"
        who = "".join(c if c.isalnum() or c in "-._" else "-" for c in who) or "all"
        return "pihole-peek-%s-%s%s" % (who, datetime.now().strftime("%Y%m%d-%H%M"),
                                        SUFFIX[self.out_format])

    def save(self):
        if not self.output:
            return
        path = filedialog.asksaveasfilename(
            title=self.tr("save_title"), initialfile=self._suggested_name(),
            defaultextension=SUFFIX[self.out_format])
        if not path:
            return
        try:
            with open(path, "wb") as fh:
                fh.write(self.output)
        except OSError as e:
            messagebox.showerror("pihole-peek", self.tr("cannot_write", path, e.strerror))
            return
        self.set_note("written", path)

    def open_browser(self):
        if not self.output:
            return
        fd, path = tempfile.mkstemp(prefix="pihole-peek-", suffix=".html")
        with os.fdopen(fd, "wb") as fh:
            fh.write(self.output)
        webbrowser.open(path if os.name == "nt" else "file://" + path)
        self.set_note("opened", path)

    def close(self):
        """Do not leave a child reading the Pi-hole after the window is gone."""
        p = self.proc
        if p and p.poll() is None:
            p.terminate()
        self.winfo_toplevel().destroy()


def _size(n):
    for unit in ("B", "kB", "MB"):
        if n < 1024 or unit == "MB":
            return "%d %s" % (n, unit) if unit == "B" else "%.1f %s" % (n, unit)
        n /= 1024.0


def main():
    if not os.path.isfile(CLI):
        sys.stderr.write("pihole-peek-gui: pihole-peek.py is not next to this "
                         "file (looked in %s)\n" % SELF_DIR)
        return 1

    if os.name == "nt":  # otherwise the window is blurred on a scaled display
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass

    try:
        code, out, _ = run_cli(["-V"], timeout=20)
        version = out.decode("utf-8", "replace").strip() if code == 0 else ""
    except Exception as e:
        sys.stderr.write("pihole-peek-gui: cannot run %s: %s\n" % (CLI, e))
        return 1

    root = tk.Tk()
    root.title(version or "pihole-peek")
    root.minsize(700, 520)
    root.geometry("980x700")     # a sane first size; the form sits at the top
    style = ttk.Style()
    if sys.platform.startswith("linux") and "clam" in style.theme_names():
        style.theme_use("clam")      # the stock X11 theme draws flat grey boxes
    # A disabled Entry or Spinbox keeps its white field in most themes, so the
    # form has no way to show that a field does not apply. Say it in colour.
    for widget in ("TEntry", "TSpinbox", "TCombobox"):
        style.map(widget,
                  fieldbackground=[("disabled", "#e8e8e8")],
                  foreground=[("disabled", "#8a8a8a")])
    app = App(root, cli_defaults(), version)
    root.protocol("WM_DELETE_WINDOW", app.close)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
