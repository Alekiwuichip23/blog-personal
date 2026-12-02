import argparse
import getpass

from .auth import Auth
from .config import Settings
from .db import Database


def main():
    parser = argparse.ArgumentParser(description="Administración local del CMS. No importa el contenido del blog.")
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create-admin", help="Crear una administradora; contraseña solicitada sin mostrarla.")
    create.add_argument("--username", required=True)
    args = parser.parse_args()
    password = getpass.getpass("Contraseña (mínimo 12 caracteres): ")
    if password != getpass.getpass("Repite la contraseña: "):
        parser.error("Las contraseñas no coinciden.")
    settings = Settings.from_environment()
    database = Database(settings.database, settings.admin_username, settings.admin_password, settings.database_url)
    database.initialize()
    try:
        Auth(database, settings).create_admin(args.username, password)
    except ValueError as error:
        parser.error(str(error))
    print("Cuenta administradora creada. No se importó ni publicó contenido.")


if __name__ == "__main__":
    main()
