# Flora — Botanical Plant Identification & Smart Care App

Full-stack botanical plant identification, health diagnosis, smart care, and community application built with **React + TypeScript + Vite** and **Python Flask + OpenCV/NumPy + SQLite**.

## Opening & Running in VS Code

1. Extract `flora.zip` and open the `flora` folder in **VS Code** (`File → Open Folder...`).
2. **Setup Python Backend:**
   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\pip.exe install -r requirements.txt
   copy .env.example .env
   ```
   Open `backend/.env` and add your `GEMINI_API_KEY` (and optionally `PLANTNET_API_KEY`).
3. **Run Backend (or press `F5` in VS Code using the included launch configuration):**
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe app.py
   ```
   Open **`http://127.0.0.1:5000`** — Flask serves the prebuilt React app from `frontend/dist` and all `/api/*` endpoints together.
4. **(Optional) Frontend Dev Server with Hot Reload:**
   ```powershell
   cd frontend
   npm.cmd install
   npm.cmd run dev
   ```
   Then open **`http://localhost:5173`**.
5. **Run Automated Tests:**
   ```powershell
   cd backend
   .\.venv\Scripts\pytest.exe -v tests/test_floraguard.py
   ```
