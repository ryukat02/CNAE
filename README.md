# TourWise-CNAE-Processor

Serviço interno em Python para complementar as descrições dos códigos CNAE armazenados no MySQL do TourWise.

## 1. Fluxo

1. O processo Java importa os dados do Cadastur e confirma a transação no MySQL.
2. O Java envia uma requisição HTTP `POST` para o serviço Python.
3. O Python consulta os códigos distintos da tabela `cnae`.
4. O Pandas cruza os códigos do banco com a planilha XLSX oficial de referência CNAE.
5. O Python atualiza `cnae.descricao` no MySQL.
6. O backend Node.js continua consultando o mesmo banco para atender o site.

O serviço Python não substitui a API Web Data Viz. O endpoint deste projeto é interno e serve somente para disparar o processamento.

## 2. Estrutura do banco esperada

Este projeto utiliza a tabela já existente no SQL do TourWise:

```sql
CREATE TABLE cnae (
    id_cnae INT PRIMARY KEY AUTO_INCREMENT,
    codigo CHAR(7),
    descricao VARCHAR(200)
);
```

O script atualiza todas as linhas com o mesmo `codigo`. Não exige alteração no esquema atual.

**Importante:** o script pressupõe que `codigo` representa a subclasse CNAE de sete dígitos. Ele remove pontuação e espaços da representação (por exemplo, `55.10-8/01` vira `5510801`). Códigos que não resultem em exatamente sete dígitos são ignorados.

## 3. Planilha de referência

Obtenha uma planilha XLSX oficial e atualizada da classificação CNAE, preferencialmente da fonte oficial do IBGE/CONCLA.

Salve o arquivo neste caminho:

```text
data/cnae_referencia.xlsx
```

A planilha deve conter uma coluna com o código da subclasse e outra com sua denominação/descrição.

O programa tenta reconhecer automaticamente nomes comuns, como `Código`, `Subclasse`, `Denominação` e `Descrição`. Se os nomes forem diferentes, configure no `.env`:

```env
CNAE_COLUNA_CODIGO=nome exato da coluna de código
CNAE_COLUNA_DESCRICAO=nome exato da coluna de descrição
```

A planilha de referência não é incluída neste repositório. Confira se a edição e o nível de detalhamento da fonte correspondem aos códigos presentes na base do Cadastur.

## 4. Configuração

Copie `.env.example` para `.env` e preencha as credenciais:

```env
DB_HOST=mysql
DB_PORT=3306
DB_NAME=TourWise
DB_USER=usuario_do_banco
DB_PASSWORD=senha_do_banco
PROCESSOR_TOKEN=um_token_longo_e_aleatorio
CNAE_XLSX_PATH=/app/data/cnae_referencia.xlsx
```

Não envie `.env` para o GitHub. O `.gitignore` já o exclui.

## 5. Rede Docker

O container Python precisa estar na mesma rede Docker que o container MySQL e o container Java.

O exemplo `docker-compose.example.yml` utiliza uma rede externa chamada `tourwise-network`. Se o projeto já possui uma rede compartilhada, utilize o nome dela em vez de criar outra.

Se ainda não houver uma rede compartilhada, ela pode ser criada uma única vez:

```bash
docker network create tourwise-network
```

O valor `DB_HOST` deve ser o nome do serviço ou um alias DNS do MySQL nessa rede, e não necessariamente `mysql`. Verifique o nome real no Compose de vocês.

O exemplo não publica a porta 8000 no host. Assim, o endpoint fica acessível somente por containers conectados à rede Docker.

## 6. Construir e iniciar

Na pasta deste repositório:

```bash
docker compose -f docker-compose.example.yml build
docker compose -f docker-compose.example.yml up -d
```

Verifique a inicialização:

```bash
docker compose -f docker-compose.example.yml logs -f cnae-processor
```

O serviço disponibiliza:

- `GET /health`: verificação simples de funcionamento.
- `POST /processar-cnaes`: inicia o processamento, exigindo o token.

Não é necessário publicar a porta para a internet.

## 7. Integração com Java

**O Java deve chamar o Python somente depois de concluir e confirmar (commit) a importação no MySQL.**

Exemplo de chamada usando `java.net.http.HttpClient` (Java 11 ou superior):

```java
HttpClient client = HttpClient.newHttpClient();

HttpRequest request = HttpRequest.newBuilder()
    .uri(URI.create("http://cnae-processor:8000/processar-cnaes"))
    .header("X-Processor-Token", System.getenv("PROCESSOR_TOKEN"))
    .POST(HttpRequest.BodyPublishers.noBody())
    .build();

HttpResponse<String> response = client.send(
    request,
    HttpResponse.BodyHandlers.ofString()
);

if (response.statusCode() != 200) {
    throw new RuntimeException(
        "Falha no processamento dos CNAEs: " + response.body()
    );
}

System.out.println("Processamento CNAE concluído: " + response.body());
```

Imports necessários:

```java
import java.net.URI;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
```

O nome `cnae-processor` precisa resolver na rede Docker compartilhada. Se Java e Python estiverem em projetos Compose diferentes, conecte os dois à mesma rede externa.

O token deve ser configurado como variável de ambiente nos dois containers, com o mesmo valor. Não coloque o token diretamente no código Java.

Se a importação Java for executada em uma thread ou processo que não pode aguardar o Python, implemente uma estratégia de fila/repetição. Para a primeira versão acadêmica, a chamada síncrona após o commit é mais simples.

## 8. O que o processamento faz

- Lê a planilha com `pandas.read_excel`.
- Normaliza os códigos CNAE, mantendo somente os sete dígitos.
- Remove duplicidades da referência.
- Interrompe o processamento se um mesmo código tiver descrições conflitantes na planilha.
- Consulta os códigos distintos da tabela `cnae`.
- Executa `merge()` do Pandas para relacionar código e descrição.
- Atualiza as descrições correspondentes no MySQL em uma transação.
- Informa quantos códigos foram encontrados, atualizados e não tiveram correspondência.

Códigos sem correspondência não são apagados nem recebem descrição inventada. O resultado informa até 50 códigos sem correspondência para facilitar a investigação.

## 9. Testes após a integração

Antes de integrar com o Java, valide a estrutura:

```sql
SELECT id_cnae, codigo, descricao
FROM cnae
ORDER BY codigo;
```

Depois, faça uma chamada ao endpoint a partir de um container na mesma rede:

```bash
curl -X POST http://cnae-processor:8000/processar-cnaes \
  -H "X-Processor-Token: SEU_TOKEN"
```

Confira o resultado no banco:

```sql
SELECT codigo, descricao
FROM cnae
ORDER BY codigo;
```

Também teste:
- Código existente na referência.
- Código ausente na referência.
- Código repetido na tabela `cnae`.
- Descrição que já está preenchida.
- Token incorreto.
- Planilha ausente ou com nomes de colunas diferentes.

## 10. Limites e cuidados

- Faça backup do banco antes do primeiro teste de atualização.
- Confirme a coluna de código e descrição na planilha oficial escolhida.
- Confirme que os códigos do Cadastur são subclasses CNAE de sete dígitos.
- O serviço atualiza a descrição de todos os registros com o mesmo código.
- O serviço não altera a API Node.js nem a estrutura de hospedagens.
- O endpoint deve permanecer restrito à rede interna Docker.
