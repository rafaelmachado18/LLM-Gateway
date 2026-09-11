from qdrant_dao import inicializar_banco, client, NOME_COLECAO

print("Tentando criar a coleção no Qdrant...")
try:
    inicializar_banco()
    
    # Verifica se criou mesmo
    if client.collection_exists(collection_name=NOME_COLECAO):
        print("✅ SUCESSO! A coleção existe no banco de dados!")
    else:
        print("❌ FALHA! O código rodou, mas a coleção não foi criada.")
except Exception as e:
    print(f"❌ ERRO CRÍTICO AO FALAR COM O QDRANT: {e}")