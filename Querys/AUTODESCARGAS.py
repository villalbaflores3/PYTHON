import requests

file_id = "1mSwO9eyFI865prY4lQG5w4rGLCGTbX310Ujc5xtNDKc"
export_url = f"https://docs.google.com/spreadsheets/d/{file_id}/export?format=xlsx"

cookies = {"SID": "TU_COOKIE_AQUI"}  # Reemplaza con tu cookie

response = requests.get(export_url, cookies=cookies)

if response.status_code == 200:
    with open("archivo.xlsx", "wb") as file:
        file.write(response.content)
    print("Descarga completa: archivo.xlsx")
else:
    print("Error en la descarga:", response.status_code)

