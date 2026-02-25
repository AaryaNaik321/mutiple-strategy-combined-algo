from fastapi import APIRouter
import threading
from strategy2 import run_strategy_2
from token_map_loader import token_map

router = APIRouter()

@router.post("/strategy2/start")
def start_strategy2():
    threading.Thread(
        target=run_strategy_2,
        args=(token_map,),
        daemon=True
    ).start()

    return {"status": "Strategy-2 started"}
