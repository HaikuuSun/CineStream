# CineStream

Sistema de gestión de cine: **backend** FastAPI + PyMongo, **frontend** HTML/CSS/JS, **base de datos** MongoDB Atlas.

```
cine_system/
├── .vscode/            # tareas y depuración (Iniciar todo, Backend, Frontend)
├── backend/
│   ├── main.py         # App FastAPI (CORS, /api/salud, routers)
│   ├── config/database.py
│   ├── models/         # Esquemas Pydantic (Etapa 2)
│   ├── routers/        # peliculas (lectura por ahora)
│   ├── utils/validaciones.py
│   ├── tests/          # test_etapa1.py, test_etapa2.py
│   ├── crear.py        # CLI para insertar películas
│   ├── requirements.txt
│   └── .env.example
└── frontend/           # index.html, css/, js/
```

## 1. MongoDB Atlas (una sola vez)

1. En https://cloud.mongodb.com crea un clúster gratuito (M0).
2. **Database Access** → *Add New Database User*: usuario y contraseña propios, rol **Atlas admin** (el arranque crea colecciones y validadores, que requieren permisos de administración de la base).
3. **Network Access** → *Add IP Address* → *Add Current IP Address*. Si cambias de red, agrega la nueva IP.
4. **Database** → *Connect* → *Drivers* → copia la cadena `mongodb+srv://...`.
5. Si la contraseña tiene caracteres especiales (`@ : / ? # %`), codifícala en la URI (por ejemplo `@` → `%40`).

## 2. Preparar el proyecto en VS Code

Requisitos: Python 3.10 o superior y las extensiones **Python** y (opcional) **Live Server**.

```bash
cd backend
python -m venv .venv
# Windows (PowerShell):  .venv\Scripts\Activate.ps1
# macOS / Linux:         source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # en Windows: copy .env.example .env
```

Edita `backend/.env` y pon tu `MONGO_URI` y `DB_NAME`. **Nunca subas `.env` a GitHub.**
Después, en VS Code: `Ctrl+Shift+P` → *Python: Select Interpreter* → elige el de `backend/.venv`.

## 3. Ejecutar

**Opción A (recomendada):** `Ctrl+Shift+P` → *Tasks: Run Task* → **Iniciar todo**. Levanta el backend en el puerto 8000 y el frontend en el 5500.

**Opción B (manual, dos terminales):**

```bash
# Terminal 1
cd backend
python -m uvicorn main:app --reload --port 8000

# Terminal 2 (desde la carpeta raíz del proyecto)
python -m http.server 5500 --bind 127.0.0.1 --directory frontend
```

(Con Live Server basta clic derecho en `frontend/index.html` → *Open with Live Server*.)

Abre:

- Frontend: http://127.0.0.1:5500
- Documentación: [Documentacion_CineStream.docx](./Documentacion_CineStream.docx)
- Estado de la API y la BD: http://127.0.0.1:8000/api/salud

Al arrancar, el backend crea las colecciones, validadores e índices (es idempotente). En la página verás dos indicadores: **API** y **Base de datos**; si la conexión falla, aparece el motivo.

## 4. Agregar datos de prueba

```bash
cd backend
python crear.py
```

Responde las preguntas y recarga el frontend: la película aparece en la cartelera.

## 5. Pruebas

```bash
cd backend
python tests/test_etapa1.py            # conexión, colecciones, índices (usa Atlas)
python tests/test_etapa2.py            # modelos y validaciones (sin Atlas)
python tests/test_etapa2.py --atlas    # además valida documentos contra Atlas
```

## 6. Funcionalidades disponibles

- Registro e inicio de sesión con JWT y contraseñas cifradas con bcrypt.
- Perfil del usuario e historial de compras.
- CRUD administrativo de películas y usuarios.
- Gestión de funciones, cancelación y mapa de asientos.
- Compra pagada simulada con reserva atómica de asientos.
- Actualización periódica del mapa de asientos cada cinco segundos.
- Descarga de recibos PDF.
- Interfaz web compatible con escritorio y móvil.

Para crear el primer administrador:

```bash
cd backend
python crear_admin.py
```

## Problemas frecuentes

| Síntoma | Causa probable |
|---|---|
| `MONGO_URI no está configurada` | Falta `backend/.env` o aún tiene los `<...>` del ejemplo |
| `ServerSelectionTimeoutError` | Tu IP no está en Network Access, o la URI es incorrecta |
| `Authentication failed` | Usuario/contraseña erróneos o contraseña sin codificar en la URI |
| Error de permisos al inicializar | El usuario de Atlas no tiene rol Atlas admin |
| El frontend dice «sin conexión» | El backend no está corriendo, o el frontend no usa el puerto 5500 (ajusta `FRONTEND_ORIGIN` en `.env`) |
| `ModuleNotFoundError` | El intérprete de VS Code no es el del `.venv`, o falta `pip install -r requirements.txt` |
