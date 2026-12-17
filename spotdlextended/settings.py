import os
import re
import sys
import json
import platform
from pathlib import Path

if getattr(sys, 'frozen', False):
    # PyInstaller creates a temp folder and stores path in _MEIPASS, returning __file__ in that folder.
    # To save settings right next to the .exe we use sys.executable
    SETTINGS_DIR = Path(sys.executable).resolve().parent
else:
    SETTINGS_DIR = Path(__file__).resolve().parent.parent

SETTINGS_FILE = SETTINGS_DIR / "settings.json"

if os.name == 'nt':
    FALLBACK_DEFAULT_DIR = "%USERPROFILE%/Music/"
else:
    FALLBACK_DEFAULT_DIR = "~/Music/"
DEFAULT_API_ENDPOINTS = [
    "https://api.monochrome.tf",
    "https://monochrome-api.samidy.com",
    "https://hifi.geeked.wtf",
    "https://arran.monochrome.tf",
    "https://triton.squid.wtf",
    "https://wolf.qqdl.site",
    "https://maus.qqdl.site",
    "https://vogel.qqdl.site",
    "https://katze.qqdl.site",
    "https://hund.qqdl.site",
    "https://hifi-one.spotisaver.net",
    "https://hifi-two.spotisaver.net",
    "https://tidal.kinoplus.online",
    "https://tidal-api.binimum.org",
]


def translate_path_to_os(path_str):
    """Translate paths consistently between Windows and WSL/POSIX styles."""
    if not path_str:
        return path_str

    p = path_str.strip()

    if os.name == 'nt':
        p = os.path.expandvars(p)
        p = os.path.expanduser(p)
        # Translate WSL /mnt/<drive>/... -> <DRIVE>:/... before normpath
        m = re.match(r'^/mnt/([a-zA-Z])(?:/(.*))?$', p.replace('\\', '/'))
        if m:
            drive = m.group(1).upper()
            rest = m.group(2) or ""
            p = f"{drive}:/{rest}"
        return os.path.normpath(p)

    # POSIX / WSL: translate Windows %USERPROFILE% and drive letters -> /mnt/<drive>/...
    p = re.sub(r'(?i)%USERPROFILE%', '~', p)
    p = os.path.expanduser(p)
    p_fwd = p.replace('\\', '/')
    m = re.match(r'^([a-zA-Z]):/(.*)', p_fwd)
    if m:
        drive_letter = m.group(1).lower()
        rest_of_path = m.group(2)
        if os.path.exists(f"/mnt/{drive_letter}"):
            p_fwd = f"/mnt/{drive_letter}/{rest_of_path}"
        else:
            p_fwd = str(Path(__file__).resolve().parent.parent)
    return os.path.normpath(p_fwd)


def load_settings():
    if SETTINGS_FILE.exists():
        try:
            with open(SETTINGS_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}
    return {}


def save_settings(settings_data):
    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
    with open(SETTINGS_FILE, 'w', encoding='utf-8') as f:
        json.dump(settings_data, f, indent=4)


# ---------------------------------------------------------------------------
# Sockseek config helpers
# ---------------------------------------------------------------------------

def _is_wsl() -> bool:
    """Returns True when this process is running inside WSL (any version)."""
    try:
        with open("/proc/version", "r") as f:
            return "microsoft" in f.read().lower()
    except OSError:
        return False


def _wsl_windows_appdata() -> Path | None:
    """Resolve the Windows %APPDATA% directory as a Linux /mnt/... path."""
    import subprocess
    try:
        win = subprocess.run(
            ["cmd.exe", "/c", "echo %APPDATA%"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5
        )
        if win.returncode != 0:
            return None
        appdata_win = win.stdout.strip()
        if not appdata_win or "%" in appdata_win:
            return None
        wsl = subprocess.run(
            ["wslpath", "-u", appdata_win],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=5
        )
        if wsl.returncode == 0 and wsl.stdout.strip():
            return Path(wsl.stdout.strip())
    except Exception:
        pass
    return None


def _get_sockseek_config_dir() -> Path:
    """Returns the PRIMARY (write-target) sockseek config directory for this OS."""
    if platform.system() == "Windows":
        appdata = os.environ.get("APPDATA")
        if appdata:
            return Path(appdata) / "sockseek"
        return Path.home() / "AppData" / "Roaming" / "sockseek"
    return Path("~/.config/sockseek").expanduser()


def _get_default_music_dir() -> str:
    """Returns the OS-appropriate default music directory for the config template."""
    if platform.system() == "Windows":
        userprofile = os.environ.get("USERPROFILE", str(Path.home()))
        return str(Path(userprofile) / "Music")
    return str(Path("~/Music").expanduser())


def _all_sockseek_config_files() -> list[Path]:
    """Returns every sockseek.conf path that should be checked for credentials."""
    primary = _get_sockseek_config_dir() / "sockseek.conf"
    candidates: list[Path] = [primary]

    if platform.system() != "Windows" and _is_wsl():
        appdata = _wsl_windows_appdata()
        if appdata:
            win_conf = appdata / "sockseek" / "sockseek.conf"
            if win_conf != primary:
                candidates.append(win_conf)

    return candidates


_PLACEHOLDER_NAMES = frozenset({
    "your_username_here",
    "your-soulseek-username",
    "your_soulseek_username",
})
_PLACEHOLDER_PASSWORDS = frozenset({
    "your_soulseek_password",
    "your_password_here",
    "",
})


def _read_sockseek_creds(config_file: Path) -> tuple[str, str]:
    """Return (username, password) parsed from *config_file*."""
    if not config_file.exists():
        return "", ""
    try:
        username = ""
        password = ""
        for raw_line in config_file.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            k = k.strip().lower()
            v = v.strip()
            if k == "username":
                username = v
            elif k == "password":
                password = v
        return username, password
    except Exception:
        return "", ""


def _has_valid_creds(config_file: Path) -> bool:
    """Returns True if *config_file* contains non-placeholder Soulseek credentials."""
    username, password = _read_sockseek_creds(config_file)
    return bool(
        username and username not in _PLACEHOLDER_NAMES
        and password and password not in _PLACEHOLDER_PASSWORDS
    )


def get_sockseek_status() -> tuple[Path, str | None, bool]:
    """Return (config_path, username_or_none, has_valid_creds)."""
    config_files = _all_sockseek_config_files()
    for f in config_files:
        if _has_valid_creds(f):
            username, _ = _read_sockseek_creds(f)
            return f, username, True
    return config_files[0], None, False


def save_sockseek_creds(username: str, password: str, target_file: Path | None = None) -> Path:
    """Write or update Soulseek credentials in sockseek.conf, preserving other options."""
    config_file = target_file or (_get_sockseek_config_dir() / "sockseek.conf")
    config_file.parent.mkdir(parents=True, exist_ok=True)

    if config_file.exists():
        lines = config_file.read_text(encoding="utf-8").splitlines()
        new_lines = []
        seen_user = False
        seen_pass = False
        for line in lines:
            stripped = line.strip()
            if stripped and not stripped.startswith("#") and "=" in stripped:
                key = stripped.split("=", 1)[0].strip().lower()
                if key == "username":
                    new_lines.append(f"username = {username}")
                    seen_user = True
                    continue
                if key == "password":
                    new_lines.append(f"password = {password}")
                    seen_pass = True
                    continue
            new_lines.append(line)
        if not seen_user:
            new_lines.insert(0, f"username = {username}")
        if not seen_pass:
            new_lines.insert(1, f"password = {password}")
        config_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
    else:
        config_file.write_text(
            f"# Sockseek Configuration\n"
            f"username = {username}\n"
            f"password = {password}\n"
            f"output-dir = {_get_default_music_dir()}\n\n"
            f"# Optional: set preferred format\n"
            f"pref-format = mp3,flac\n"
            f"pref-length-tol = 3\n"
            f"length-tol = -1\n"
            f"pref-min-bitrate = 320\n"
            f"pref-max-samplerate = 48000\n\n"
            f"# Job engine optimization\n"
            f"concurrent-jobs = 5\n"
            f"concurrent-searches = 3\n",
            encoding="utf-8",
        )
    return config_file


def _masked_input(prompt: str) -> str:
    """Read a line from the console, echoing asterisks instead of typed characters."""
    if not sys.stdin.isatty():
        return input(prompt).strip()
    sys.stdout.write(prompt)
    sys.stdout.flush()
    chars = []
    try:
        if sys.platform == "win32":
            import msvcrt
            while True:
                ch = msvcrt.getwch()
                if ch in ("\r", "\n"):
                    break
                if ch == "\x03":
                    raise KeyboardInterrupt
                if ch in ("\x08", "\b"):
                    if chars:
                        chars.pop()
                        sys.stdout.write("\b \b")
                        sys.stdout.flush()
                    continue
                if ch in ("\x00", "\xe0"):
                    msvcrt.getwch()
                    continue
                chars.append(ch)
                sys.stdout.write("*")
                sys.stdout.flush()
        else:
            import termios
            import tty
            fd = sys.stdin.fileno()
            old = termios.tcgetattr(fd)
            try:
                tty.setcbreak(fd)
                while True:
                    ch = sys.stdin.read(1)
                    if ch in ("\r", "\n", ""):
                        break
                    if ch == "\x03":
                        raise KeyboardInterrupt
                    if ch in ("\x7f", "\x08"):
                        if chars:
                            chars.pop()
                            sys.stdout.write("\b \b")
                            sys.stdout.flush()
                        continue
                    chars.append(ch)
                    sys.stdout.write("*")
                    sys.stdout.flush()
            finally:
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
    finally:
        sys.stdout.write("\n")
        sys.stdout.flush()
    return "".join(chars).strip()


def ensure_soulseek_config():
    """Ensures a valid Soulseek config exists with real credentials."""
    config_files = _all_sockseek_config_files()
    if any(_has_valid_creds(f) for f in config_files):
        return

    primary_config = config_files[0]
    print(f"\n[🔑] \033[1mSoulseek Credentials Required\033[0m")
    print("To download tracks, SpotDLextended needs a Soulseek P2P account.")
    print("If you don't have a Soulseek account, one will be created for you with the credentials below.")
    if len(config_files) > 1:
        checked = ", ".join(str(f) for f in config_files)
        print(f"  [ℹ️] Checked: {checked}")
    username = input("Enter your Soulseek username: ").strip()
    password = _masked_input("Enter your Soulseek password: ")

    saved_path = save_sockseek_creds(username, password, primary_config)
    print(f"  [✓] Soulseek configuration saved to {saved_path}")


def _prompt_bool(prompt_text: str, default: bool) -> bool:
    raw = input(prompt_text).strip().lower()
    if not raw:
        return default
    return raw in ("y", "yes", "true", "1", "on")


def _run_onboarding(settings: dict) -> dict:
    """First-run onboarding for download_dir, get_extended_mixes, and Soulseek creds."""
    default_raw = settings.get("download_dir", FALLBACK_DEFAULT_DIR)
    default_resolved = translate_path_to_os(default_raw)

    print(f"\n[👋] \033[1mWelcome to SpotDLextended!\033[0m")
    print(f"First-time setup (settings will be saved to: {SETTINGS_FILE})\n")

    entered_dir = input(f"1. Save / Library folder (current: {default_resolved}): ").strip()
    settings["download_dir"] = entered_dir if entered_dir else default_resolved

    ext_default = settings.get("get_extended_mixes", True)
    ext_current = "Yes" if ext_default else "No"
    settings["get_extended_mixes"] = _prompt_bool(
        f"2. Search for Extended / Club / Original mixes first? (current: {ext_current}, y/n): ",
        ext_default,
    )

    conf_path, existing_user, has_creds = get_sockseek_status()
    if has_creds:
        print(f"3. Soulseek credentials already found in {conf_path} (user: {existing_user}).")
        if _prompt_bool("   Update Soulseek credentials? (current: No, y/n): ", False):
            new_user = input(f"   Soulseek username (current: {existing_user}): ").strip() or existing_user
            new_pass = _masked_input("   Soulseek password (Enter to keep current): ")
            if new_pass:
                save_sockseek_creds(new_user, new_pass, conf_path)
                print(f"   [✓] Updated credentials in {conf_path}")
            else:
                print("   [-] Password blank; kept existing credentials.")
    else:
        print(f"3. Soulseek credentials required (will save to {conf_path}):")
        print("   If you don't have a Soulseek account, one will be created for you with the credentials below.")
        print("   (⚠︎ credentials are never stored locally. For new accounts, please choose a unique username)")
        new_user = input("   Soulseek username: ").strip()
        new_pass = _masked_input("   Soulseek password: ")
        if new_user and new_pass:
            save_sockseek_creds(new_user, new_pass, conf_path)
            print(f"   [✓] Soulseek credentials saved to {conf_path}")
        else:
            print("   [⚠] Skipped Soulseek credentials; downloads will fail until configured.")

    settings.setdefault("api_endpoints", DEFAULT_API_ENDPOINTS)
    settings.setdefault("full_overwrite", False)
    settings.setdefault("playlist_only", False)
    save_settings(settings)
    print(f"\n  [✓] Saved settings to {SETTINGS_FILE}")
    return settings


def get_settings():
    """Loads settings.json; runs first-time onboarding if settings.json is missing or incomplete."""
    is_first_run = not SETTINGS_FILE.exists()
    settings = load_settings()

    if is_first_run or "download_dir" not in settings:
        return _run_onboarding(settings)

    needs_save = False
    if "api_endpoints" not in settings:
        settings["api_endpoints"] = DEFAULT_API_ENDPOINTS
        needs_save = True
    if "full_overwrite" not in settings:
        settings["full_overwrite"] = False
        needs_save = True
    if "playlist_only" not in settings:
        settings["playlist_only"] = False
        needs_save = True
    if "get_extended_mixes" not in settings:
        settings["get_extended_mixes"] = True
        needs_save = True

    if needs_save:
        save_settings(settings)

    ensure_soulseek_config()
    return settings


def print_settings_summary(settings: dict):
    """Print active settings and config file locations."""
    conf_path, slsk_user, has_creds = get_sockseek_status()
    raw_dir = settings.get("download_dir", FALLBACK_DEFAULT_DIR)
    resolved_dir = translate_path_to_os(raw_dir)
    dir_display = resolved_dir if raw_dir == resolved_dir else f"{resolved_dir} (saved: {raw_dir})"
    mapping = settings.get("rekordbox_path_mapping") or "None"
    slsk_display = f"{conf_path} (user: {slsk_user})" if has_creds else f"{conf_path} (not set)"

    print("\n── Current Settings ────────────────────────────────────")
    print(f"  Settings file    : {SETTINGS_FILE}")
    print(f"  Sockseek config  : {slsk_display}")
    print(f"  Save directory   : {dir_display}")
    print(f"  Extended mixes   : {'On' if settings.get('get_extended_mixes', True) else 'Off'}")
    print(f"  Full overwrite   : {'On' if settings.get('full_overwrite', False) else 'Off'}")
    print(f"  Playlist only    : {'On' if settings.get('playlist_only', False) else 'Off'}")
    print(f"  Rekordbox map    : {mapping}")
    print("────────────────────────────────────────────────────────")


def edit_settings_menu(settings: dict) -> dict:
    """Interactive menu to view and update all settings and Soulseek credentials."""
    while True:
        conf_path, slsk_user, has_creds = get_sockseek_status()
        raw_dir = settings.get("download_dir", FALLBACK_DEFAULT_DIR)
        resolved_dir = translate_path_to_os(raw_dir)
        mapping = settings.get("rekordbox_path_mapping") or "None"

        print("\n── Settings Menu ───────────────────────────────────────")
        print(f"  [1] Save directory        : {resolved_dir}")
        print(f"  [2] Target Extended mixes : {'On' if settings.get('get_extended_mixes', True) else 'Off'}")
        print(f"  [3] Full overwrite (-f)   : {'On' if settings.get('full_overwrite', False) else 'Off'}")
        print(f"  [4] Playlist-only (-p)    : {'On' if settings.get('playlist_only', False) else 'Off'}")
        print(f"  [5] Rekordbox mapping     : {mapping}")
        print(f"  [6] Soulseek credentials  : {slsk_user if has_creds else 'NOT SET'} ({conf_path})")
        print("  [0] Back")
        print("────────────────────────────────────────────────────────")

        choice = input("Select option [0-6]: ").strip().lower()
        if choice in ("", "0", "b", "back", "q"):
            return settings

        if choice == "1":
            entered = input(f"New save directory [{resolved_dir}] (Enter to keep): ").strip()
            if entered:
                settings["download_dir"] = entered
                save_settings(settings)
                print(f"  [✓] Save directory updated -> {translate_path_to_os(entered)}")
        elif choice == "2":
            settings["get_extended_mixes"] = not settings.get("get_extended_mixes", True)
            save_settings(settings)
            print(f"  [✓] Extended mixes first: {'On' if settings['get_extended_mixes'] else 'Off'}")
        elif choice == "3":
            settings["full_overwrite"] = not settings.get("full_overwrite", False)
            save_settings(settings)
            print(f"  [✓] Full overwrite: {'On' if settings['full_overwrite'] else 'Off'}")
        elif choice == "4":
            settings["playlist_only"] = not settings.get("playlist_only", False)
            save_settings(settings)
            print(f"  [✓] Playlist-only mode: {'On' if settings['playlist_only'] else 'Off'}")
        elif choice == "5":
            print(f"  Current mapping: {mapping}")
            raw_map = input("Enter 'src -> dest' (e.g. /mnt/d/ -> D:/), 'clear', or Enter to keep: ").strip()
            if raw_map.lower() == "clear":
                settings.pop("rekordbox_path_mapping", None)
                save_settings(settings)
                print("  [✓] Cleared Rekordbox mapping.")
            elif "->" in raw_map:
                src, dst = (part.strip() for part in raw_map.split("->", 1))
                if src and dst:
                    settings["rekordbox_path_mapping"] = {src: dst}
                    save_settings(settings)
                    print(f"  [✓] Rekordbox mapping set to {{{src!r}: {dst!r}}}")
            elif raw_map:
                print("  [⚠] Expected format 'src -> dest'; keeping existing mapping.")
        elif choice == "6":
            _, cur_pass = _read_sockseek_creds(conf_path)
            new_user = input(f"Soulseek username [{slsk_user or ''}]: ").strip() or (slsk_user or "")
            new_pass = _masked_input("Soulseek password (Enter to keep current): ") or cur_pass
            if new_user and new_pass and new_pass not in _PLACEHOLDER_PASSWORDS:
                saved = save_sockseek_creds(new_user, new_pass, conf_path)
                print(f"  [✓] Soulseek credentials saved to {saved}")
            else:
                print("  [⚠] Both username and password are required; unchanged.")
        else:
            print("  Invalid choice.")


def print_settings_summary(settings: dict):
    """Print active settings and config file locations."""
    conf_path, slsk_user, has_creds = get_sockseek_status()
    raw_dir = settings.get("download_dir", FALLBACK_DEFAULT_DIR)
    resolved_dir = translate_path_to_os(raw_dir)
    dir_display = resolved_dir if raw_dir == resolved_dir else f"{resolved_dir} (saved: {raw_dir})"
    mapping = settings.get("rekordbox_path_mapping") or "None"
    slsk_display = f"{conf_path} (user: {slsk_user})" if has_creds else f"{conf_path} (not set)"

    print("\n── Current Settings ────────────────────────────────────")
    print(f"  Settings file    : {SETTINGS_FILE}")
    print(f"  Sockseek config  : {slsk_display}")
    print(f"  Save directory   : {dir_display}")
    print(f"  Extended mixes   : {'On' if settings.get('get_extended_mixes', True) else 'Off'}")
    print(f"  Full overwrite   : {'On' if settings.get('full_overwrite', False) else 'Off'}")
    print(f"  Playlist only    : {'On' if settings.get('playlist_only', False) else 'Off'}")
    print(f"  Rekordbox map    : {mapping}")
    print("────────────────────────────────────────────────────────")


def edit_settings_menu(settings: dict) -> dict:
    """Interactive menu to view and update all settings and Soulseek credentials."""
    while True:
        conf_path, slsk_user, has_creds = get_sockseek_status()
        raw_dir = settings.get("download_dir", FALLBACK_DEFAULT_DIR)
        resolved_dir = translate_path_to_os(raw_dir)
        mapping = settings.get("rekordbox_path_mapping") or "None"

        print("\n── Settings Menu ───────────────────────────────────────")
        print(f"  [1] Save directory       : {resolved_dir}")
        print(f"  [2] Extended mixes first : {'On' if settings.get('get_extended_mixes', True) else 'Off'}")
        print(f"  [3] Full overwrite (-f)  : {'On' if settings.get('full_overwrite', False) else 'Off'}")
        print(f"  [4] Playlist-only (-p)   : {'On' if settings.get('playlist_only', False) else 'Off'}")
        print(f"  [5] Rekordbox mapping    : {mapping}")
        print(f"  [6] Soulseek credentials : {slsk_user if has_creds else 'NOT SET'} ({conf_path})")
        print("  [0] Back")
        print("────────────────────────────────────────────────────────")

        choice = input("Select option [0-6]: ").strip().lower()
        if choice in ("", "0", "b", "back", "q"):
            return settings

        if choice == "1":
            entered = input(f"New save directory [{resolved_dir}] (Enter to keep): ").strip()
            if entered:
                settings["download_dir"] = entered
                save_settings(settings)
                print(f"  [✓] Save directory updated -> {translate_path_to_os(entered)}")
        elif choice == "2":
            settings["get_extended_mixes"] = not settings.get("get_extended_mixes", True)
            save_settings(settings)
            print(f"  [✓] Extended mixes first: {'On' if settings['get_extended_mixes'] else 'Off'}")
        elif choice == "3":
            settings["full_overwrite"] = not settings.get("full_overwrite", False)
            save_settings(settings)
            print(f"  [✓] Full overwrite: {'On' if settings['full_overwrite'] else 'Off'}")
        elif choice == "4":
            settings["playlist_only"] = not settings.get("playlist_only", False)
            save_settings(settings)
            print(f"  [✓] Playlist-only mode: {'On' if settings['playlist_only'] else 'Off'}")
        elif choice == "5":
            print(f"  Current mapping: {mapping}")
            raw_map = input("Enter 'src -> dest' (e.g. /mnt/d/ -> D:/), 'clear', or Enter to keep: ").strip()
            if raw_map.lower() == "clear":
                settings.pop("rekordbox_path_mapping", None)
                save_settings(settings)
                print("  [✓] Cleared Rekordbox mapping.")
            elif "->" in raw_map:
                src, dst = (part.strip() for part in raw_map.split("->", 1))
                if src and dst:
                    settings["rekordbox_path_mapping"] = {src: dst}
                    save_settings(settings)
                    print(f"  [✓] Rekordbox mapping set to {{{src!r}: {dst!r}}}")
            elif raw_map:
                print("  [⚠] Expected format 'src -> dest'; keeping existing mapping.")
        elif choice == "6":
            _, cur_pass = _read_sockseek_creds(conf_path)
            new_user = input(f"Soulseek username [{slsk_user or ''}]: ").strip() or (slsk_user or "")
            new_pass = _masked_input("Soulseek password (Enter to keep current): ") or cur_pass
            if new_user and new_pass and new_pass not in _PLACEHOLDER_PASSWORDS:
                saved = save_sockseek_creds(new_user, new_pass, conf_path)
                print(f"  [✓] Soulseek credentials saved to {saved}")
            else:
                print("  [⚠] Both username and password are required; unchanged.")
        else:
            print("  Invalid choice.")
