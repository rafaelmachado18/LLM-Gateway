from database.qdrant_dao import inicializar_banco, client, NOME_COLECAO

print(f"Tentando criar a coleção '{NOME_COLECAO}' no Qdrant...")
try:
    inicializar_banco()

    if client.collection_exists(collection_name=NOME_COLECAO):
        print(f"✅ SUCESSO! A coleção '{NOME_COLECAO}' existe no banco de dados!")
    else:
        print("❌ FALHA! O código rodou, mas a coleção não foi criada.")
except Exception as e:
    print(f"❌ ERRO CRÍTICO AO FALAR COM O QDRANT: {e}")
