
from cnae_processor import processar_cnaes

try:
    resultado = processar_cnaes()

    print("\nProcessamento concluído!")
    print("Códigos consultados:", resultado["codigos_consultados"])
    print("Códigos encontrados:", resultado["codigos_encontrados"])
    print("Registros atualizados:", resultado["registros_atualizados"])

    print(
        "Códigos sem correspondência:",
        resultado["codigos_sem_correspondencia"]
    )

except Exception as erro:
    print("Erro no processamento:")
    print(erro)
