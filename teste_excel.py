
import pandas as pd

arquivo = "data/cnae_referencia.xlsx"

try:
    planilha = pd.read_excel(arquivo, header=2)

    print("Colunas encontradas:")
    print(planilha.columns.tolist())

    print("\nPrimeiros 20 registros:")
    print(planilha.head(20).to_string())

except Exception as erro:
    print("Erro ao ler a planilha:")
    print(erro)
