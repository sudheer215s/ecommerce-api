# E-Commerce API

A modern, scalable e-commerce backend API built with FastAPI, PostgreSQL, and Redis. This API provides comprehensive functionality for managing products, orders, payments, and user authentication.

## Features

- **User Authentication & Authorization** - JWT-based authentication with role-based access control
- **Product Management** - Complete CRUD operations for products and categories
- **Shopping Cart** - Redis-backed cart system for high performance
- **Order Processing** - Full order lifecycle management
- **Payment Integration** - Stripe payment processing with webhook support
- **Image Upload** - AWS S3 integration for product images
- **Inventory Management** - Real-time inventory tracking
- **API Documentation** - Auto-generated OpenAPI/Swagger documentation

## Tech Stack

- **Framework**: FastAPI
- **Database**: PostgreSQL with SQLAlchemy ORM
- **Cache**: Redis
- **Payment**: Stripe
- **Storage**: AWS S3
- **Authentication**: JWT (python-jose)
- **Migrations**: Alembic
- **Task Queue**: Celery
- **Validation**: Pydantic

## Project Structure

```
ecommerce-api/
├── app/
│   ├── api/v1/          # API endpoints
│   │   └── endpoints/   # Route handlers
│   ├── core/            # Core functionality
│   ├── models/          # SQLAlchemy models
│   ├── repositories/    # Data access layer
│   ├── schemas/         # Pydantic schemas
│   ├── services/        # Business logic
│   ├── config.py        # Configuration
│   ├── database.py      # Database setup
│   └── main.py          # Application entry point
├── alembic/             # Database migrations
├── tests/               # Test suite
├── .env.example         # Environment variables template
└── docker-compose.yml   # Docker configuration
```

## Installation

### Prerequisites

- Python 3.11+
- PostgreSQL 14+
- Redis 6+
- Poetry (recommended) or pip

### Setup

1. Clone the repository:
```bash
git clone <repository-url>
cd ecommerce-api
```

2. Install dependencies:
```bash
poetry install
```

Or using pip:
```bash
pip install -r requirements.txt
```

3. Configure environment variables:
```bash
cp .env.example .env
# Edit .env with your configuration
```

4. Run database migrations:
```bash
alembic upgrade head
```

## Configuration

Create a `.env` file based on `.env.example`:

```env
# Database
DATABASE_URL=postgresql+asyncpg://user:password@localhost:5432/ecommerce

# Redis
REDIS_URL=redis://localhost:6379/0

# JWT
SECRET_KEY=your-secret-key-here
ACCESS_TOKEN_EXPIRE_MINUTES=30

# Stripe
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...

# AWS S3
AWS_ACCESS_KEY_ID=your-access-key
AWS_SECRET_ACCESS_KEY=your-secret-key
AWS_BUCKET_NAME=your-bucket-name
```

## Running the Application

### Development

```bash
poetry run uvicorn app.main:app --reload
```

Or using the Makefile:
```bash
make dev
```

### Production

```bash
poetry run uvicorn app.main:app --host 0.0.0.0 --port 8000
```

### Docker

```bash
docker-compose up -d
```

## API Documentation

Once the server is running, access the interactive API documentation:

- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc
- **OpenAPI JSON**: http://localhost:8000/openapi.json

### API Endpoints

#### Authentication
- `POST /api/v1/auth/register` - Register new user
- `POST /api/v1/auth/login` - User login
- `POST /api/v1/auth/refresh` - Refresh access token

#### Products
- `GET /api/v1/products` - List products
- `GET /api/v1/products/{id}` - Get product details
- `POST /api/v1/products` - Create product (admin)
- `PUT /api/v1/products/{id}` - Update product (admin)
- `DELETE /api/v1/products/{id}` - Delete product (admin)

#### Categories
- `GET /api/v1/categories` - List categories
- `POST /api/v1/categories` - Create category (admin)

#### Cart
- `GET /api/v1/cart` - Get user cart
- `POST /api/v1/cart/items` - Add item to cart
- `PUT /api/v1/cart/items/{id}` - Update cart item
- `DELETE /api/v1/cart/items/{id}` - Remove from cart

#### Orders
- `GET /api/v1/orders` - List user orders
- `POST /api/v1/orders` - Create order
- `GET /api/v1/orders/{id}` - Get order details

#### Webhooks
- `POST /api/v1/webhooks/stripe` - Stripe webhook handler

## Testing

Run tests with pytest:

```bash
poetry run pytest
```

With coverage:
```bash
poetry run pytest --cov=app
```

## Development Tools

### Code Formatting
```bash
make format
```

### Linting
```bash
make lint
```

### Type Checking
```bash
make type-check
```

## License

MIT
