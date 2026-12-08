from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

ProductName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=160)]
Quantity = Annotated[int, Field(ge=0, le=1_000_000_000, strict=True)]
Price = Annotated[float, Field(ge=0, allow_inf_nan=False)]
ProductStatus = Literal["available", "unavailable"]


class BaseSchema(BaseModel):
    """Schema base com campos comuns"""

    model_config = ConfigDict(from_attributes=True, extra="forbid")


class ProductBase(BaseSchema):
    """Schema base do produto (campos que ProductIn e ProductOut partilham)"""

    name: ProductName = Field(..., description="Nome do produto")
    quantity: Quantity = Field(..., description="Quantidade em estoque")
    price: Price = Field(..., description="Preço do produto")
    status: ProductStatus = Field(..., description="Status do produto (available, unavailable)")


class ProductIn(ProductBase):
    """Schema para os dados de entrada do produto (o que o cliente envia)"""

    pass


class ProductOut(ProductBase):
    """Schema para os dados de saída do produto (o que a API retorna)"""

    uuid: UUID = Field(..., description="ID único do produto")
    created_at: datetime = Field(..., description="Data de criação")
    updated_at: datetime = Field(..., description="Data da última atualização")


class ProductUpdate(BaseSchema):
    """Schema para atualizar um produto (todos os campos são opcionais)"""

    name: ProductName | None = Field(None, description="Nome do produto")
    quantity: Quantity | None = Field(None, description="Quantidade em estoque")
    price: Price | None = Field(None, description="Preço do produto")
    status: ProductStatus | None = Field(None, description="Status do produto")

    updated_at: datetime | None = Field(None, description="Data da última atualização")

    @model_validator(mode="after")
    def nonempty_update(self):
        if not self.model_dump(exclude_none=True):
            raise ValueError("Informe ao menos um campo para atualizar")
        return self


class StockAdjustment(BaseSchema):
    delta: int = Field(
        strict=True,
        ge=-1_000_000,
        le=1_000_000,
        description="Variação inteira do estoque; não é uma reserva nem um envio externo",
    )

    @model_validator(mode="after")
    def nonzero(self):
        if self.delta == 0:
            raise ValueError("O ajuste deve ser diferente de zero")
        return self
