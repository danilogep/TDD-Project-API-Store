from datetime import UTC, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from store.core.db import get_db
from store.core.exceptions import DatabaseException
from store.repositories.product import ProductRepository
from store.schemas.product import ProductIn, ProductOut, ProductUpdate, StockAdjustment
from store.usecases.product import ProductUsecase

router = APIRouter()


def get_repository(db: AsyncIOMotorDatabase = Depends(get_db)):
    return ProductRepository(db_client=db)


def get_usecase(repo: ProductRepository = Depends(get_repository)):
    return ProductUsecase(repository=repo)


@router.post("/", status_code=status.HTTP_201_CREATED, response_model=ProductOut)
async def post(body: ProductIn, usecase: ProductUsecase = Depends(get_usecase)):
    try:
        return await usecase.create(body=body)
    except DatabaseException as erro:
        # `from erro` preserva a causa no traceback do servidor; o cliente
        # continua recebendo uma mensagem generica, sem detalhe do banco.
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Ocorreu um erro ao inserir o produto.",
        ) from erro


# 2. MÉTODO 'GET'
@router.get("/", status_code=status.HTTP_200_OK, response_model=list[ProductOut])
async def get(
    # 3. Adiciona os query parameters (opcionais)
    price_min: float | None = Query(None, ge=0, allow_inf_nan=False),
    price_max: float | None = Query(None, ge=0, allow_inf_nan=False),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0, le=10000),
    usecase: ProductUsecase = Depends(get_usecase),
):
    """
    Endpoint para listar todos os produtos (com filtros de preço).
    """
    # 4. Passe os filtros para o usecase
    if price_min is not None and price_max is not None and price_min >= price_max:
        raise HTTPException(422, "price_min deve ser menor que price_max; limites são exclusivos")
    return await usecase.list(price_min=price_min, price_max=price_max, limit=limit, offset=offset)


@router.post("/{uuid}/stock-adjustments", response_model=ProductOut)
async def adjust_stock(
    uuid: UUID, body: StockAdjustment, repo: ProductRepository = Depends(get_repository)
):
    product = await repo.adjust_stock(uuid, body.delta, datetime.now(UTC))
    if product:
        return ProductOut(**product.model_dump())
    if await repo.get(uuid) is None:
        raise HTTPException(404, "Produto não encontrado")
    raise HTTPException(409, "Estoque insuficiente ou ajuste acima do limite permitido")


@router.get("/{uuid}", status_code=status.HTTP_200_OK, response_model=ProductOut)
async def get_one(uuid: UUID, usecase: ProductUsecase = Depends(get_usecase)):
    """
    Endpoint para buscar um produto por UUID.
    """
    product = await usecase.get(uuid=uuid)

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Produto não encontrado com o uuid: {uuid}",
        )

    return product


@router.put("/{uuid}", status_code=status.HTTP_200_OK, response_model=ProductOut)
async def put(uuid: UUID, body: ProductUpdate, usecase: ProductUsecase = Depends(get_usecase)):
    """
    Endpoint para atualizar um produto por UUID.
    """
    product = await usecase.update(uuid=uuid, body=body)

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Produto não encontrado com o uuid: {uuid}",
        )

    return product


@router.delete("/{uuid}", status_code=status.HTTP_204_NO_CONTENT)
async def delete(uuid: UUID, usecase: ProductUsecase = Depends(get_usecase)):
    """
    Endpoint para apagar um produto por UUID.
    """
    deleted = await usecase.delete(uuid=uuid)

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Produto não encontrado com o uuid: {uuid}",
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
