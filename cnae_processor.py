import logging
import os
import re
import unicodedata
from pathlib import Path

import pandas as pd

from database import conectar

logger = logging.getLogger(__name__)

def normalizar_cabecalho(valor):
    texto = str(valor).strip().lower()
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]", "", texto)


def normalizar_codigo(valor):
    """
    Mantém somente os dígitos do CNAE.
    A subclasse CNAE deve possuir exatamente 7 dígitos.
    """
    if pd.isna(valor):
        return None

    texto = str(valor).strip()

    # Trata valores numéricos que eventualmente chegam como '5510801.0'.
    if re.fullmatch(r"\d+\.0+", texto):
        texto = texto.split(".")[0]

    codigo = re.sub(r"\D", "", texto)

    if len(codigo) != 7:
        return None

    return codigo


def localizar_colunas(planilha):
    """Identifica colunas de código e descrição por nomes comuns."""
    mapa = {normalizar_cabecalho(coluna): coluna for coluna in planilha.columns}

    codigo_config = os.getenv("CNAE_COLUNA_CODIGO", "").strip()
    descricao_config = os.getenv("CNAE_COLUNA_DESCRICAO", "").strip()

    if codigo_config:
        chave = normalizar_cabecalho(codigo_config)
        if chave not in mapa:
            raise ValueError(
                f"A coluna de código configurada ({codigo_config}) não existe na planilha. "
                f"Colunas encontradas: {list(planilha.columns)}"
            )
        coluna_codigo = mapa[chave]
    else:
        candidatos_codigo = ["codigo", "codigocnae", "cnae", "subclasse", "codigosubclasse"]
        coluna_codigo = next((mapa[c] for c in candidatos_codigo if c in mapa), None)

    if descricao_config:
        chave = normalizar_cabecalho(descricao_config)
        if chave not in mapa:
            raise ValueError(
                f"A coluna de descrição configurada ({descricao_config}) não existe na planilha. "
                f"Colunas encontradas: {list(planilha.columns)}"
            )
        coluna_descricao = mapa[chave]
    else:
        candidatos_descricao = [
            "denominacao", "descricao", "descricaocnae",
            "denominacaosubclasse", "descricaosubclasse"
        ]
        coluna_descricao = next(
            (mapa[c] for c in candidatos_descricao if c in mapa), None
        )

    if not coluna_codigo or not coluna_descricao:
        raise ValueError(
            "Não foi possível identificar as colunas de código e descrição. "
            "Configure CNAE_COLUNA_CODIGO e CNAE_COLUNA_DESCRICAO no .env. "
            f"Colunas encontradas: {list(planilha.columns)}"
        )

    return coluna_codigo, coluna_descricao


def carregar_referencia(caminho):
    if not caminho.is_file():
        raise FileNotFoundError(
            f"Planilha de referência não encontrada: {caminho}. "
            "Coloque o XLSX oficial na pasta data ou ajuste CNAE_XLSX_PATH."
        )

    referencia = pd.read_excel(caminho, dtype=str, header=2)
    coluna_codigo, coluna_descricao = localizar_colunas(referencia)

    referencia = referencia[[coluna_codigo, coluna_descricao]].copy()
    referencia.columns = ["codigo", "descricao"]

    referencia["codigo"] = referencia["codigo"].apply(normalizar_codigo)
    referencia["descricao"] = (
        referencia["descricao"]
        .fillna("")
        .astype(str)
        .str.strip()
        .str.replace(r"\s+", " ", regex=True)
    )

    referencia = referencia[
        referencia["codigo"].notna() & (referencia["descricao"] != "")
    ]

    # Não escolhe uma descrição arbitrariamente se a fonte tiver conflito.
    conflitos = (
        referencia.groupby("codigo")["descricao"]
        .nunique()
        .loc[lambda serie: serie > 1]
    )
    if not conflitos.empty:
        exemplos = conflitos.index.tolist()[:10]
        raise ValueError(
            "A planilha possui códigos CNAE com descrições divergentes. "
            f"Exemplos: {exemplos}"
        )

    referencia = referencia.drop_duplicates(subset=["codigo"])
    return referencia


def processar_cnaes():
    caminho = Path(
        os.getenv("CNAE_XLSX_PATH", "/app/data/cnae_referencia.xlsx")
    )

    referencia = carregar_referencia(caminho)

    conexao = conectar()
    try:
        cursor = conexao.cursor()

        # A tabela cnae já existe no script SQL do TourWise.
        cursor.execute("""
            SELECT DISTINCT codigo
            FROM cnae
            WHERE codigo IS NOT NULL
              AND TRIM(codigo) <> ''
        """)

        codigos_banco = [linha[0] for linha in cursor.fetchall()]
        banco = pd.DataFrame({"codigo_original": codigos_banco})

        if banco.empty:
            cursor.close()
            return {
                "codigos_consultados": 0,
                "codigos_encontrados": 0,
                "registros_atualizados": 0,
                "codigos_sem_correspondencia": [],
            }

        banco["codigo"] = banco["codigo_original"].apply(normalizar_codigo)
        banco = banco[banco["codigo"].notna()].drop_duplicates(subset=["codigo"])

        # O merge relaciona os códigos do MySQL às descrições da planilha oficial.
        cruzamento = banco.merge(
            referencia,
            on="codigo",
            how="left",
            indicator=True,
        )

        encontrados = cruzamento[cruzamento["_merge"] == "both"].copy()
        nao_encontrados = cruzamento[cruzamento["_merge"] == "left_only"]

        atualizacoes = [
            (linha.descricao, linha.codigo)
            for linha in encontrados[["descricao", "codigo"]].itertuples(index=False)
        ]

        if atualizacoes:
            cursor.executemany(
                """
                UPDATE cnae
                SET descricao = %s
                WHERE codigo = %s
                  AND (descricao IS NULL OR descricao <> %s)
                """,
                [(descricao, codigo, descricao) for descricao, codigo in atualizacoes],
            )

        registros_atualizados = cursor.rowcount
        conexao.commit()
        cursor.close()

        sem_correspondencia = nao_encontrados["codigo"].dropna().tolist()

        return {
            "codigos_consultados": int(len(banco)),
            "codigos_encontrados": int(len(encontrados)),
            "registros_atualizados": int(registros_atualizados),
            "quantidade_sem_correspondencia": int(len(sem_correspondencia)),
            "codigos_sem_correspondencia": sem_correspondencia[:50],
        }

    except Exception:
        conexao.rollback()
        raise
    finally:
        conexao.close()
