import argparse
import webbrowser


def main():
    parser = argparse.ArgumentParser(
        description="Abre una pagina en el navegador para hacer consultas manuales."
    )
    parser.add_argument(
        "--url",
        required=True,
        help="URL que quieres abrir en el navegador.",
    )
    args = parser.parse_args()

    print(f"Abriendo navegador en: {args.url}")
    webbrowser.open(args.url, new=2)

    print("\nHaz tu consulta manual en el navegador.")
    print("Cuando termines, regresa a esta ventana y presiona ENTER.")
    input("\nENTER para finalizar: ")

    print("Proceso finalizado.")


if __name__ == "__main__":
    main()
