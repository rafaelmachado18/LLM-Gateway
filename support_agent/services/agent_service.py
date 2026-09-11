from sqlalchemy.orm import Session

from database import models
from services.ai_service import classificar_intencao, gerar_resposta_agente, gerar_embeddings
from database.qdrant_dao import buscar_fontes, formatar_contexto


class SupportAgent:
    def __init__(self, db: Session, session_id: str):
        self.db = db
        self.session_id = session_id

    def garantir_sessao(self, user_name: str | None = None) -> models.UserSession:
        """Cria a sessão na primeira mensagem e atualiza o nome se vier no request."""
        sessao = (
            self.db.query(models.UserSession)
            .filter(models.UserSession.session_id == self.session_id)
            .first()
        )

        if sessao is None:
            sessao = models.UserSession(session_id=self.session_id, user_name=user_name)
            self.db.add(sessao)
            self.db.commit()
            self.db.refresh(sessao)
            return sessao

        if user_name and sessao.user_name != user_name:
            sessao.user_name = user_name
            self.db.commit()
            self.db.refresh(sessao)

        return sessao

    def obter_historico_formatado(self, max_caracteres=4000):
        """Sliding window para controle de tokens."""
        mensagens = (
            self.db.query(models.ChatMessage)
            .filter(models.ChatMessage.session_id == self.session_id)
            .order_by(models.ChatMessage.created_at.desc())
            .limit(10)
            .all()
        )

        mensagens_cronologicas = mensagens[::-1]
        historico_texto = ""

        for msg in reversed(mensagens_cronologicas):
            linha = f"{msg.role.upper()}: {msg.content}\n"
            if len(historico_texto) + len(linha) > max_caracteres:
                break
            historico_texto = linha + historico_texto

        return historico_texto.strip()

    def salvar_mensagem(self, role: str, content: str):
        nova_msg = models.ChatMessage(
            session_id=self.session_id,
            role=role,
            content=content,
        )
        self.db.add(nova_msg)
        self.db.commit()

    async def processar_pergunta(self, pergunta_usuario: str, user_name: str | None = None) -> dict:
        sessao = self.garantir_sessao(user_name)
        historico = self.obter_historico_formatado()

        intencao = await classificar_intencao(pergunta_usuario, historico)

        fontes: list[dict] = []
        contexto = ""
        if intencao == "BUSCA":
            vetores = await gerar_embeddings([pergunta_usuario], task_type="RETRIEVAL_QUERY")
            fontes = buscar_fontes(vetores[0], incluir_texto=True)
            contexto = formatar_contexto(fontes)

        resposta = await gerar_resposta_agente(
            pergunta_usuario,
            historico,
            contexto,
            user_name=sessao.user_name,
            busca_sem_fontes=(intencao == "BUSCA" and not fontes),
        )

        self.salvar_mensagem("user", pergunta_usuario)
        self.salvar_mensagem("assistant", resposta)

        fontes_resposta = [
            {
                "arquivo": fonte.get("arquivo"),
                "chunk_id": fonte.get("chunk_id"),
                "pagina": fonte.get("pagina"),
                "score": fonte.get("score"),
            }
            for fonte in fontes
        ]

        return {
            "resposta": resposta,
            "intencao": intencao,
            "user_name": sessao.user_name,
            "usou_rag": bool(fontes),
            "fontes": fontes_resposta,
        }
