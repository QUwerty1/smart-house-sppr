# Frontend СППР энергосбережения

Vue 3 + TypeScript + Vite интерфейс для REST API СППР.

## Запуск

Из каталога `frontend`:

```bash
npm install
npm run dev
```

По умолчанию интерфейс доступен на `http://localhost:5173`. API ожидается на
`http://127.0.0.1:8000/api`; адрес можно изменить через `VITE_API_URL`.

```bash
VITE_API_URL=http://127.0.0.1:8000/api npm run dev
```

Production-проверка выполняется командой `npm run build`.
