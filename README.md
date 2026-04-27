## LogiFlow (Group 11)

LogiFlow is a Flask web application that enables customers to create shipment requests, track packages, manage delivery addresses, and receive status notifications. Warehouse staff can coordinate pickups, assign carriers, update shipment status, and monitor operations.

## Tech

- Python + Flask
- MySQL (PyMySQL)
- APScheduler (background scheduler)

## Getting started (Windows)

### 1) Create a virtual environment

```bash
python -m venv .venv
.venv\Scripts\activate
```

### 2) Install dependencies

```bash
pip install -r group11/requirements.txt
```

### 3) Create the MySQL database + tables

- Create a database named `logi_db`
- Run the SQL in `group11/app/table_scripts.sql`

> The app currently reads DB settings from `group11/config.py` (defaults: user `root`, password `root`, host `localhost`).

### 4) Run the app

```bash
python group11/run.py
```

Open the URL printed in the terminal (Flask default is `http://127.0.0.1:5000/`).

## Project structure

- `group11/run.py`: Flask entrypoint
- `group11/app/`: Flask app package (routes, templates)
- `group11/app/templates/`: HTML templates
- `group11/notification.py`: notification logic
- `group11/docs/`: project docs
