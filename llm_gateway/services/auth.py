from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from database.connection import get_db
from database.models import ApiKey


def require_api_key(
    x_api_key: str = Header(..., description="Chave de identificação da equipe"),
    db: Session = Depends(get_db),
) -> ApiKey:
    registro = db.query(ApiKey).filter(ApiKey.key == x_api_key).first()
    if registro is None or not registro.active:
        raise HTTPException(status_code=401, detail="API key inválida ou inativa")
    return registro


def seed_api_keys(db: Session, keys: list[tuple[str, str]]):
    for key, team in keys:
        existente = db.query(ApiKey).filter(ApiKey.key == key).first()
        if existente is None:
            db.add(ApiKey(key=key, team=team, active=True))
    db.commit()
