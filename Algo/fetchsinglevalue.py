import pandas as pd
from typing import Dict, Any, Optional
import logging

logger = logging.getLogger(__name__)


class ContractResolver:
    """Handles contract resolution for options trading"""

    def __init__(
        self,
        csv_path: str = r"C:\Users\user\Desktop\Algo\getAllContract_clean.csv"
    ):
        self.csv_path = csv_path
        self._df: Optional[pd.DataFrame] = None

    @property
    def df(self) -> pd.DataFrame:
        if self._df is None:
            self._df = pd.read_csv(self.csv_path)

            self._df["StrikePrice"] = pd.to_numeric(
                self._df["StrikePrice"], errors="coerce"
            )
            self._df["OptionType"] = self._df["OptionType"].astype(str).str.strip()
            self._df["Symbol"] = self._df["Symbol"].astype(str).str.strip()
            self._df["ExpiryDate"] = pd.to_datetime(
                self._df["ExpiryDate"], errors="coerce", dayfirst=True
            )

        return self._df

    def resolve_options(
        self, symbol: str, strike: float, expiry_input: str
    ) -> Dict[str, Dict[str, Any]]:

        strike_rows = self.df[
            (self.df["Symbol"] == symbol)
            & (self.df["StrikePrice"] == float(strike))
            & (self.df["OptionType"].isin(["CE", "PE"]))
        ]

        expiry_date = pd.to_datetime(expiry_input, dayfirst=True)

        strike_rows = strike_rows[
            strike_rows["ExpiryDate"].dt.date == expiry_date.date()
        ]

        if len(strike_rows) != 2:
            raise ValueError(
                f"Expected CE & PE for {symbol} {strike} {expiry_input}, "
                f"found {strike_rows['OptionType'].tolist()}"
            )

        ce_row = strike_rows[strike_rows["OptionType"] == "CE"].iloc[0]
        pe_row = strike_rows[strike_rows["OptionType"] == "PE"].iloc[0]

        return {
            "CE": {
                "greekToken": str(ce_row["GreekToken"]),
                "tradingSymbol": ce_row["TradingSymbol"],
            },
            "PE": {
                "greekToken": str(pe_row["GreekToken"]),
                "tradingSymbol": pe_row["TradingSymbol"],
            },
        }

    def get_contract_details(self, greek_token: str) -> Optional[Dict[str, Any]]:
        row = self.df[self.df["GreekToken"] == greek_token]
        if row.empty:
            return None

        c = row.iloc[0]
        return {
            "greekToken": str(c["GreekToken"]),
            "exchangeToken": str(c["ExchangeToken"]),
            "symbol": c["Symbol"],
            "expiryDate": (
                c["ExpiryDate"].strftime("%d-%b-%y")
                if pd.notna(c["ExpiryDate"])
                else None
            ),
            "optionType": c["OptionType"],
            "strikePrice": float(c["StrikePrice"]),
            "lotSize": int(c["LotSize"]),
            "tradingSymbol": c["TradingSymbol"],
        }


def main():
    resolver = ContractResolver()

    symbol = "NIFTY"
    strike = 25400
    expiry = "24-FEB-26"
    print("🔍 Resolving contracts...")
    result = resolver.resolve_options(symbol, strike, expiry)

    print("✅ CE:", result["CE"])
    print("✅ PE:", result["PE"])


if __name__ == "__main__":
    main()
