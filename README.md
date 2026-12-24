Study Necessary Planner
Вебплатформа для планування навчання та сесії на мікросервісній архітектурі.
Команда: Сидоренко М., Бескровних А.


ПЗ 2. Архітектура та контейнеризація
- [Схема архітектури](docs/architecture.png)
- [docker-compose.yml](docker-compose.yml)
- Dockerfile сервісів: [Auth](services/auth-service/Dockerfile), [Study Plan](services/plan-service/Dockerfile)
- [API Gateway (Nginx)](gateway)
- [Схеми та користувачі бази даних](db/init.sql)

ПЗ 3. Обов'язкові сервіси
- [Auth Service](services/auth-service)
- [Study Plan Service](services/plan-service)
- [Вебсайт](frontend)
- Тести: [Auth](services/auth-service/tests), [Study Plan](services/plan-service/tests)

ПЗ 4. Бажані функції та RabbitMQ
- [Ролі та рівні доступу](services/plan-service/app/access.py)
- [Гнучкий час і накладки](services/plan-service/app/timing.py)
- Обмін подіями: [Auth](services/auth-service/app/events.py), [Study Plan](services/plan-service/app/events.py), [Sharing & Social](services/social-service/app/events.py)

ПЗ 5. Додатковий сервіс і Kubernetes
- [Sharing & Social Service](services/social-service)
- [Розгортання в Kubernetes (k3s)](k8s)
- [Моніторинг: Prometheus і Grafana](monitoring)

Запуск
1. Скопіювати `.env.example` у `.env` і задати паролі.
2. Виконати `docker compose up -d --build`.
3. Відкрити http://localhost:8080


Дякую за увагу, успіхів.
