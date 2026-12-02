# Procura

Procura is a Django-based procurement management platform for purchase requests, suppliers, quotations, approvals, and contracts.

## Local setup (Windows PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
$env:DJANGO_SECRET_KEY = (& python -c "import secrets; print(secrets.token_urlsafe(50))")
python manage.py migrate
python manage.py runserver
```

Set `DJANGO_SECRET_KEY` in each new terminal before running Django commands. Keep the key private; never commit it. The `.env.example` file is a placeholder, not a usable secret.

Run the test suite with:

```powershell
python manage.py test
```
