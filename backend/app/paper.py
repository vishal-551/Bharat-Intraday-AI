from datetime import datetime
from zoneinfo import ZoneInfo
from uuid import uuid4

class PaperBook:
    def __init__(self): self.trades = []
    def add_trade(self, order):
        trade = {"id":str(uuid4()), **order, "status":"OPEN_PAPER",
                 "created_at":datetime.now(ZoneInfo("Asia/Kolkata")).isoformat()}
        self.trades.insert(0, trade)
        return trade
    def list_trades(self): return {"mode":"PAPER_ONLY","trades":self.trades}
