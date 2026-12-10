import logging
import os
import secrets

from fastapi import FastAPI, Header, HTTPException

from cnae_processor import processar_cnaes

from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format="%(asctime)s [%(levelname)s] %(name)s - %(message)s",
)
logger = logging.getLogger("tourwise-cnae-processor")

app = FastAPI(
    title="TourWise CNAE Processor",
    description="Serviço interno para enriquecer os códigos CNAE no MySQL.",
    version="1.0.0",
)

PROCESSOR_TOKEN = os.getenv("PROCESSOR_TOKEN", "")


@app.get("/health")
def health():
    return {"status": "ok", "service": "tourwise-cnae-processor"}


@app.post("/processar-cnaes")
def processar(
    x_processor_token: str = Header(default="", alias="X-Processor-Token"),
):
    if not PROCESSOR_TOKEN:
        logger.error("PROCESSOR_TOKEN não foi configurado.")
        raise HTTPException(status_code=500, detail="Serviço não configurado.")

    if not secrets.compare_digest(x_processor_token, PROCESSOR_TOKEN):
        raise HTTPException(status_code=401, detail="Token inválido.")

    try:
        resultado = processar_cnaes()
        logger.info("Processamento concluído: %s", resultado)
        return {
            "mensagem": "Processamento de CNAEs concluído.",
            **resultado,
        }
    except Exception:
        logger.exception("Falha ao processar os CNAEs.")
        raise HTTPException(
            status_code=500,
            detail="Não foi possível processar os CNAEs. Consulte os logs do serviço.",
        )
