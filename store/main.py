from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pymongo.errors import PyMongoError

# 1. Importa o router do produto
from store.controllers.product import router as product_router

app = FastAPI(title="Store API")


@app.exception_handler(RequestValidationError)
async def invalid_request(request: Request, exc: RequestValidationError):
    # Omitir o input também permite rejeitar NaN/Infinity sem erro ao serializar
    # a própria resposta de validação e sem refletir dados enviados pelo cliente.
    errors = [{k: e[k] for k in ("loc", "msg", "type")} for e in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(PyMongoError)
async def database_unavailable(request: Request, exc: PyMongoError):
    return JSONResponse(
        status_code=503,
        content={"detail": "Banco temporariamente indisponível."},
        headers={"Retry-After": "5"},
    )


@app.get("/healthcheck")
async def healthcheck():
    return {"status": "ok"}


# 2. Inclui o router na sua aplicação, com um prefixo
app.include_router(product_router, prefix="/products", tags=["products"])
