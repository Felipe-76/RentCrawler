# RentCrawler

Crawlers para sites de aluguel com persistência em banco de dados não relacional e deduplicação de itens usando banco em memória. 

O projeto visa agregar as informações disponíveis em sites de aluguel em um único local para facilitar a busca de um novo apartamento e ter mais parâmetros de busca além dos que os sites disponibilizam.

## Sites de aluguel

- [VivaReal](https://vivareal.com.br/)
- [ZAP Imóveis](https://www.zapimoveis.com.br/)
- [QuintoAndar](https://www.quintoandar.com.br/)
- [OLX](https://www.olx.com.br/) via feed autorizado

## Requisitos

- Python 3.11+ (o projeto indica Python 3.12 para pyenv)
- Poetry
- Docker Compose v2 para executar MongoDB e Redis localmente

## Execução

Os crawlers usam o Redis para fazer o controle da extração, então é necessário configurar o acesso ao banco antes de executar.
As informações necessárias para realizar a requisição para cada site estão mapeadas em JSON na pasta `data`.
Esse mapeamento é utilizado na extração dos dados de cada site e pode ser atualizado conforme a necessidade, de acordo com o seguinte formato:

```json
{
  "data": {
    "method": "",
    "url": "",
    "headers": {
    },
    "body": ""
  },
  "params": {
    "page_start": 1,
    "total_pages": 10,
    "page_size": 10
  }
}
```

Os valores no campo `data` serão repassados para um [`scrapy.Request`](https://docs.scrapy.org/en/latest/topics/request-response.html#request-objects), então é possível adicionar qualquer parâmetro que a classe aceita via esse arquivo JSON.
O campo `params` define os seguintes parâmetros de paginação:

- **`page_start`**
  - Número da página que a extração do crawler deve partir.
- **`total_pages`**
  - Quantidade máxima de páginas processadas pelo crawler.
- **`page_size`**
  - Número de propriedades que será retornado na requisição. 

Os crawlers usam as urls internas de cada site para extrair os dados ao invés de acessar a página de busca. 
As configurações em `data` buscam aluguéis no **Rio de Janeiro**. Viva Real e ZAP usam o filtro da cidade. O QuintoAndar usa também uma área de mapa aproximada da Zona Sul. O monitor aplica os filtros de bairro, metragem e custo depois da coleta.

Mais informações em:
- https://docs.scrapy.org/en/latest/topics/developer-tools.html#the-network-tool
- https://docs.scrapy.org/en/latest/topics/dynamic-content.html

## Configuração local

Na raiz do projeto, crie o arquivo `.env` uma vez com senhas aleatórias. Se já existir um volume MongoDB, use as credenciais com que ele foi inicializado.

```sh
(
  umask 077
  set -C
  cat > .env <<EOF
MONGO_INITDB_DATABASE=rent
MONGO_INITDB_ROOT_USERNAME=root
MONGO_INITDB_ROOT_PASSWORD=$(openssl rand -hex 24)
REDIS_PASSWORD=$(openssl rand -hex 24)
EOF
)
```

```sh
docker compose up -d
poetry install
```

O Redis (`127.0.0.1:6379`) e o MongoDB (`127.0.0.1:27017`) ficam acessíveis somente pela máquina local. Se você já tiver iniciado o Compose antigo, use `docker compose up -d --remove-orphans` para remover o contêiner antigo do Mongo Express.

## Rodar

Carregue o `.env` na sessão do terminal e enfileire a busca. Para o primeiro teste, ajuste `params.total_pages` para `1` no JSON do site escolhido.

```sh
set -a
. ./.env
set +a
poetry run python run_spider.py vr
poetry run scrapy crawl viva_real
```

| Site | Argumento de `run_spider.py` | Spider e coleção no MongoDB |
| --- | --- | --- |
| VivaReal | `vr` | `viva_real` |
| ZAP Imóveis | `zap` | `zap` |
| QuintoAndar | `qa` | `quinto_andar` |
| OLX | `olx` com `--config` | `olx` |

O script e o crawler usam o mesmo Redis. Se estiver usando bancos externos, defina `REDIS_URL` e `MONGODB_URI` no ambiente. Reserve uma instância Redis para o crawler e permita somente clientes confiáveis, pois o agendador lê requisições serializadas dessa instância.

O crawler fica aguardando novos trabalhos no Redis. Para consultar as listagens, abra o shell do MongoDB em outro terminal. Informe a senha do MongoDB quando o shell solicitar.

```sh
docker compose exec mongodb mongosh --username root --authenticationDatabase admin rent --password
```

```js
db.viva_real.findOne()
```

## Alertas de aluguel na Zona Sul do Rio

O monitor procura imóveis residenciais com **40 m² ou mais** e **custo mensal abaixo de R$ 5.400** em Copacabana, Botafogo, Gávea, Jardim Botânico, Ipanema, Leblon, Flamengo, Urca, Leme e Horto. Ele verifica o MongoDB a cada 20 segundos e mostra primeiro os anúncios mais recentes. A janela padrão é de quatro horas, usando a data de publicação quando disponível ou o primeiro registro no banco. Cada anúncio gera um alerta por portal, salvo na coleção `rio_alerts`.

Para receber avisos no celular sem depender do computador, use **Criar alerta** no [ZAP](https://ajuda.zapimoveis.com.br/s/article/criar-alerta-e-salvar-busca), no [Viva Real](https://www.vivareal.com.br/aluguel/rj/rio-de-janeiro/zona-sul/) e no [QuintoAndar](https://www.quintoandar.com.br/ajuda/artigo/como-funciona-a-busca-por-imovel-para-alugar-2PkMszVIrE8sDVDLxRO6zr). Se o filtro do portal limitar só o aluguel, confira o total com os encargos antes de marcar a visita. Se Horto não aparecer como bairro, procure pela região no mapa de Jardim Botânico.

Use apenas fontes que autorizem a coleta automatizada. Para testar uma consulta, reduza `params.total_pages` a `1` no JSON do portal e execute os comandos abaixo com o `.env` carregado. O crawler e o monitor ficam em terminais separados.

```sh
poetry run scrapy crawl viva_real
poetry run python run_spider.py vr
poetry run python watch_rio.py --mac-notification
```

Para repetir uma consulta autorizada, use `poetry run python run_spider.py vr --config data/viva_real.json --every-minutes 15` com um intervalo permitido pela fonte. O monitor ordena por data os anúncios já coletados. Para buscar primeiro os anúncios mais recentes no portal, a fonte precisa fornecer ordenação por publicação no arquivo de consulta.

O monitor funciona também no terminal sem `--mac-notification`. Para QuintoAndar e OLX, usa o total mensal fornecido pela fonte. Para Viva Real e ZAP, soma aluguel, condomínio e o IPTU anual informado dividido por 12. Valores ausentes impedem a confirmação do orçamento. O terminal mostra o link do anúncio junto do alerta.

### Feed OLX

A OLX exige autorização para coleta automatizada. O spider `olx` consulta um feed HTTPS autorizado de imóveis para aluguel. Ele requer uma configuração própria e grava os anúncios na coleção `olx`, que o monitor do Rio já consulta. [Termos da OLX](https://ajuda.olx.com.br/s/article/termos-e-condicoes-de-uso)

No arquivo de configuração, substitua a URL de exemplo pela do feed. Inclua `data.headers` se o provedor exigir cabeçalhos.

```json
{"data": {"url": "https://feed.example/olx-rio"}}
```

O feed deve devolver uma lista de anúncios de aluguel. Use valores em reais e metros quadrados. Envie o total mensal com aluguel e encargos quando a fonte puder confirmá-lo. O monitor só alerta quando esse total estiver disponível. Envie `published_at` em ISO 8601, com fuso horário, quando a data de publicação estiver disponível.

```json
{
  "listings": [
    {
      "id": "123",
      "url": "https://rj.olx.com.br/imoveis/anuncio-exemplo-123",
      "city": "Rio de Janeiro",
      "neighborhood": "Botafogo",
      "property_type": "apartamento",
      "area_m2": 40,
      "monthly_rent_brl": 4300,
      "monthly_total_brl": 5200,
      "published_at": "2026-01-01T09:30:00-03:00"
    }
  ]
}
```

Com o `.env` carregado, execute o crawler, o enfileirador e o monitor em terminais separados.

```sh
poetry run scrapy crawl olx
poetry run python run_spider.py olx --config /caminho/olx-rio.json
poetry run python watch_rio.py
```

Para repetir a consulta, use `--every-minutes` com um intervalo permitido pelo provedor. O app da OLX também oferece [alertas de buscas salvas](https://ajuda.olx.com.br/s/article/favoritos-buscas-anuncios).

# License

Distributed under the GNU License. See LICENSE for more information.
