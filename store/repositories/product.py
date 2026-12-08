from uuid import UUID

from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument
from pymongo.results import DeleteResult

from store.core.db import mongo_client
from store.models.product import ProductModel
from store.schemas.product import ProductUpdate


class ProductRepository:
    def __init__(self, db_client: AsyncIOMotorDatabase = None):
        self.db = db_client if db_client is not None else mongo_client.get_database()
        self.collection = self.db["products"]

    async def create(self, product_model: ProductModel) -> bool:
        result = await self.collection.insert_one(product_model.model_dump())
        return result.acknowledged

    # 2. MÉTODO 'LIST'
    async def list(
        self,
        price_min: float | None = None,
        price_max: float | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[ProductModel]:
        """
        Lista produtos, opcionalmente filtrando por preço.
        """
        # 3. Constroi a query de filtro
        filter_query = {}
        price_filter = {}

        if price_min is not None:
            price_filter["$gt"] = price_min  # "greater than"

        if price_max is not None:
            price_filter["$lt"] = price_max  # "less than"

        if price_filter:
            filter_query["price"] = price_filter

        # 4. Usa a query de filtro no 'find'
        products = [
            ProductModel(**{k: v for k, v in item.items() if k != "_id"})
            async for item in self.collection.find(filter_query)
            .sort([("created_at", 1), ("_id", 1)])
            .skip(offset)
            .limit(limit)
        ]
        return products

    async def get(self, uuid: UUID) -> ProductModel | None:
        """
        Busca um produto pelo UUID.
        """
        product_data = await self.collection.find_one({"uuid": uuid})

        if product_data:
            return ProductModel(**{k: v for k, v in product_data.items() if k != "_id"})
        return None

    async def update(self, uuid: UUID, product_update: ProductUpdate) -> ProductModel | None:
        """
        Atualiza um produto pelo UUID.
        """
        update_data = product_update.model_dump(exclude_none=True)

        updated = await self.collection.find_one_and_update(
            {"uuid": uuid},
            {"$set": update_data},
            return_document=ReturnDocument.AFTER,
        )
        return ProductModel(**{k: v for k, v in updated.items() if k != "_id"}) if updated else None

    async def adjust_stock(self, uuid: UUID, delta: int, updated_at) -> ProductModel | None:
        """A condição e a variação são executadas na mesma operação do MongoDB."""
        bounds = {"$gte": -delta} if delta < 0 else {"$lte": 1_000_000_000 - delta}
        updated = await self.collection.find_one_and_update(
            {"uuid": uuid, "quantity": bounds},
            {"$inc": {"quantity": delta}, "$set": {"updated_at": updated_at}},
            return_document=ReturnDocument.AFTER,
        )
        return ProductModel(**{k: v for k, v in updated.items() if k != "_id"}) if updated else None

    async def delete(self, uuid: UUID) -> bool:
        """
        Apaga um produto pelo UUID.
        """
        result: DeleteResult = await self.collection.delete_one({"uuid": uuid})
        return result.deleted_count > 0
