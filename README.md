# ShiftWise

Rosters for hospital teams: doctors request time off and swap shifts, managers generate, check and publish rosters.

- `backend/shiftwise_backend`: Django REST API. The scheduler is in `algorithm/`.
- `frontend`: React app built with Vite.

## Running locally

Backend, from `backend/shiftwise_backend`, with the settings below in `shiftwise_backend/.env`:

```
pip install -r requirements.txt
python manage.py migrate
python manage.py make_admin you@example.com --name "Your Name"
python manage.py runserver
```

Frontend, from `frontend`:

```
npm install
npm run dev
```

## Backend settings

| Name | Needed | Purpose |
|---|---|---|
| `SECRET_KEY` | yes | Signs sessions |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | yes | PostgreSQL |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS` | yes | Sign-in codes and notifications |
| `CORS_ALLOWED_ORIGINS` | in production | Address of the frontend, such as `https://example.com`. Comma-separated |
| `ALLOWED_HOSTS` | if the backend moves | Address of the backend. Comma-separated |
| `TIME_ZONE` | recommended | Such as `Asia/Kolkata`. Decides when a day starts. Default `UTC` |
| `DEBUG` | local only | `True` for detailed errors. Default `False` |
| `DEFAULT_FROM_EMAIL` | no | Sender address |
| `SESSION_HOURS`, `REMEMBER_DAYS` | no | How long a sign-in lasts (12 hours), and with "Keep me signed in" (30 days) |

The frontend reads the backend's address from `VITE_API_BASE_URL`.

## How rosters work

1. A manager creates a period and its teams. It starts as a draft only managers can see.
2. Generating fills every shift with someone from each team, without breaking the limits set under Scheduling rules. Shifts nobody can cover are reported. It uses OR-Tools (`algorithm/solver.py`), takes up to about 8 seconds, and evens out nights and weekends using the last three months.
3. Publishing shows it to doctors and notifies them. Later edits, swaps and restores are recorded in its history.

Doctors can add their shifts to their own calendar with a private link (`/api/calendar/<secret>.ics`). The secret in the address is the only protection, so treat server logs that contain it as private.

Totals and streaks are always calculated from saved rosters and approved requests, so editing an old roster needs no other changes.

## Tests

`python manage.py test` from the backend folder, and `npm run lint` from `frontend`.
