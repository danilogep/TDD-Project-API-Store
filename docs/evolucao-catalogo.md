# Evolução do catálogo e estoque

Validação realizada em 8 de dezembro de 2026, com MongoDB 7.0 real em um container local descartável. Resultado: 46 testes aprovados, 214 statements e 100% de cobertura de linhas. Cobertura não substitui análise de segurança ou teste em produção.

## Problemas reproduzidos e corrigidos

| Antes | Depois | Evidência |
| --- | --- | --- |
| Nome vazio, estoque negativo e status arbitrário eram aceitos | Schemas limitam tamanho e domínio, rejeitam campos desconhecidos, quantidades fracionárias/booleanas e preços não finitos | Testes parametrizados antes da persistência; o primeiro teste falhou com HTTP 201 antes da correção |
| A listagem carregava toda a coleção | Página padrão de 20, máximo de 100, offset até 10.000 e ordenação estável por data e `_id` | Páginas sem interseção e filtros exercitados contra MongoDB |
| Repetir uma atualização sem mudar valores podia devolver 404 | `find_one_and_update` retorna atomicamente o documento resultante, inclusive em no-op | Duas atualizações com mesmo preço e timestamp retornam 200 |
| Leitura e gravação separadas não protegem baixas concorrentes | Ajuste por delta com condição de saldo e `$inc` na mesma operação | 12 tentativas de retirar uma unidade de um saldo 5: cinco HTTP 200, sete HTTP 409, saldo final zero |
| Falha do driver podia chegar sem contrato uniforme ao cliente | Resposta 503 genérica, sem mensagem interna, com Retry-After | Teste injeta erro contendo detalhe sensível fictício e confere que ele não aparece na resposta |

## Uso

```http
GET /products/?limit=20&offset=0&price_min=10&price_max=100
POST /products/{uuid}/stock-adjustments
Content-Type: application/json

{"delta":-1}
```

Os limites de preço permanecem exclusivos (`>` e `<`), preservando o contrato anterior. Zero no estoque e no preço são aceitos. Ajuste zero é rejeitado. Campos enviados como null não apagam valores; um corpo sem alteração válida é rejeitado.

## Tradeoffs explícitos

- Ajustes não têm chave de idempotência. Repetir a mesma chamada executa outro ajuste; não retente operações de escrita automaticamente após resultado desconhecido.
- A garantia de não ficar negativo pertence à operação de ajuste. O PUT legado ainda permite definir o estoque absoluto e não possui controle de versão; não misture os dois fluxos como se houvesse reserva transacional de pedidos.
- Paginação por offset é simples e limitada; inserções/exclusões entre requisições podem deslocar páginas. Um cursor será necessário para navegação consistente sobre catálogo em alteração intensa.
- Preços seguem float para compatibilidade do desafio. Não há cálculo financeiro nem checkout; uma evolução financeira deve migrar o contrato para centavos inteiros ou Decimal128 com arredondamento definido.
- O campo updated_at manual foi mantido por compatibilidade do exercício. Não serve como registro de auditoria confiável.
- A API não tem autenticação, autorização por organização, rate limiting ou transporte de pagamentos. É um projeto local de portfólio, não um serviço pronto para exposição pública.

## Reproduzir com banco descartável

```powershell
docker run --detach --rm --name portfolio-store-mongo --publish 127.0.0.1:27028:27017 mongo:7.0
$env:MONGODB_URL_TEST='mongodb://127.0.0.1:27028'
poetry run pytest --cov --cov-report=term-missing
docker stop portfolio-store-mongo
```

Use um MongoDB exclusivamente de teste: a fixture limpa a coleção products do banco test_store antes e depois de cada teste. Não aponte essa variável para um banco de aplicação. O CI já utiliza o seu próprio serviço MongoDB.
