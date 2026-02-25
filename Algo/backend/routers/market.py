from fastapi import APIRouter
from redis_store import get_atm, get_index_ltp

router = APIRouter()

@router.get("/atm")
def atm():
    return {"atm": get_atm()}

@router.get("/index")
def index_ltp():
    return {"ltp": get_index_ltp()}
