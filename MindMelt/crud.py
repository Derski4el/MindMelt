from sqlalchemy.orm import Session
import models
import schemas

def get_history(db: Session, skip: int = 0, limit: int = 100):
    """
    Retrieve request history records.
    """
    return db.query(models.RequestHistory).order_by(models.RequestHistory.id.desc()).offset(skip).limit(limit).all()

def create_request_history(db: Session, history_data: schemas.RequestHistoryCreate):
    """
    Create a new request history record.
    """
    db_history = models.RequestHistory(**history_data.dict())
    db.add(db_history)
    db.commit()
    db.refresh(db_history)
    return db_history