import pandas as pd
from sklearn.feature_extraction.text import CountVectorizer
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import MultinomialNB
from sklearn.metrics import accuracy_score

# 1️ Cargar el dataset asegurando que tiene las columnas correctas
archivo_csv = "C/Users/ANALISTA_CC/CELULAR EXPRESS SA DE CV/HISTORICO - Documentos/CATALOGOS/GENERO/GENERO.csv"  # Reemplaza con la ruta de tu archivo
df = pd.read_csv(archivo_csv)

# 2️ Verificar que las columnas "NOMBRE" y "Genero" existen
if "NOMBRE" not in df.columns or "Genero" not in df.columns:
    raise ValueError("El archivo CSV debe contener las columnas 'NOMBRE' y 'Genero'.")

# 3️ Limpiar datos: eliminar espacios y valores nulos
df = df.dropna(subset=["NOMBRE", "Genero"])  # Eliminar filas con datos vacíos
df["NOMBRE"] = df["NOMBRE"].str.lower().str.strip()  # Convertir a minúsculas

# 4️Convertir nombres a características numéricas con n-gramas (bi/trigramas)
vectorizer = CountVectorizer(analyzer='char', ngram_range=(2, 3))  
X = vectorizer.fit_transform(df["NOMBRE"])  # Transformar nombres en vectores numéricos
y = df["Genero"]  # Etiquetas de género


# 5️ Dividir los datos en entrenamiento (80%) y prueba (20%)
X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42)


# 6️ Entrenar el modelo con Naive Bayes
modelo = MultinomialNB()
modelo.fit(X_train, y_train)

# 7️ Evaluar precisión del modelo
y_pred = modelo.predict(X_test)
precision = accuracy_score(y_test, y_pred)
print(f"✅ Precisión del modelo: {precision:.2f}")

# 8️ Función para predecir el género de un nuevo NOMBRE
def predecir_genero(NOMBRE):
    NOMBRE = NOMBRE.lower().strip()
    nombre_vectorizado = vectorizer.transform([NOMBRE])
    return modelo.predict(nombre_vectorizado)[0]

# 🔥 Prueba con algunos nombres
print(predecir_genero("Juan"))   # Ejemplo de salida: "Masculino"
print(predecir_genero("María"))  # Ejemplo de salida: "Femenino"

# 9️⃣ Guardar el modelo entrenado con nombres clasificados
df["Genero_Predicho"] = modelo.predict(X)
df.to_csv("nombres_con_prediccion.csv", index=False)
df.to_excel("nombres_con_prediccion.xlsx", index=False)


print("🚀 Proceso completado. Datos guardados en 'nombres_con_prediccion.csv' y 'nombres_con_prediccion.xlsx'.")


