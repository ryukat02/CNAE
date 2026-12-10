
from database import conectar

try:
    conexao = conectar()
    cursor = conexao.cursor()

    cursor.execute("SELECT id_cnae, codigo, descricao FROM cnae")

    resultados = cursor.fetchall()

    print("Quantidade de CNAEs encontrados:", len(resultados))
    print("\nPrimeiros registros:")

    for cnae in resultados[:10]:
        print(cnae)

    cursor.close()
    conexao.close()

except Exception as erro:
    print("Erro ao consultar os CNAEs:")
    print(erro)
