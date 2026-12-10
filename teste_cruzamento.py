
import pandas as pd
from database import conectar

# Lê a planilha CNAE
planilha = pd.read_excel(
    "data/cnae_referencia.xlsx",
    header=2
)

# Seleciona somente subclasse e denominação
referencia = planilha[["Unnamed: 4", "Denominação"]].copy()

# Remove linhas sem código ou descrição
referencia = referencia.dropna(
    subset=["Unnamed: 4", "Denominação"]
)

# Padroniza os códigos, retirando pontuação
referencia["codigo"] = (
    referencia["Unnamed: 4"]
    .astype(str)
    .str.replace("-", "", regex=False)
    .str.replace("/", "", regex=False)
)

# Conecta ao MySQL
conexao = conectar()
cursor = conexao.cursor()

cursor.execute("SELECT codigo FROM cnae")
cnaes = cursor.fetchall()

print("Resultado do cruzamento:\n")

for cnae in cnaes:
    codigo = cnae[0]

    resultado = referencia[
        referencia["codigo"] == codigo
    ]

    if not resultado.empty:
        descricao = resultado.iloc[0]["Denominação"]
        print(codigo, "-", descricao)
    else:
        print(codigo, "- Código não encontrado na planilha")

cursor.close()
conexao.close()
