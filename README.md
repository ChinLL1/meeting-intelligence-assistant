# SC3099_Group5

## Running the services

Open PowerShell in the project root and activate the virtual environment:

```powershell
cd C:\Users\ASUS\Documents\SC3099_Group5
py -3.12 -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Run each service in a separate PowerShell terminal. Activate the virtual environment in each terminal before starting the service.

### Backend

The backend needs its own dependencies and database first (see [backend/README.md](backend/README.md)):

```powershell
pip install -r backend/requirements.txt
docker compose up -d backend-db
```

```powershell
cd C:\Users\ASUS\Documents\SC3099_Group5\backend
alembic upgrade head
uvicorn src.main:app --reload --port 8000
```

Available at `http://127.0.0.1:8000`. Architecture and diagrams: [backend/docs/ARCHITECTURE.md](backend/docs/ARCHITECTURE.md).

### AI Processing Service

```powershell
cd C:\Users\ASUS\Documents\SC3099_Group5\ai-processing-service
uvicorn src.main:app --reload --port 8001
```

Available at `http://127.0.0.1:8001`.

### Knowledge Assistant Service

```powershell
cd C:\Users\ASUS\Documents\SC3099_Group5\knowledge-assistant-service
uvicorn src.main:app --reload --port 8002
```

Available at `http://127.0.0.1:8002`.
