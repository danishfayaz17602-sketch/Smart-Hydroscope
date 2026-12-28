.PHONY: api frontend test compose-up compose-down

api:
	cd backend && uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

frontend:
	cd frontend && npm install && npm run dev

test:
	cd backend && pytest -q

compose-up:
	docker compose up --build

compose-down:
	docker compose down
